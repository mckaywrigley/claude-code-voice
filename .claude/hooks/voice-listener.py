#!/usr/bin/env python3
"""
Voice control system for Claude Code on macOS.
Provides hands-free voice control through UserPromptSubmit and Stop hooks.
"""

import json
import sys
import os
import tempfile

# Track voice mode state in a temp file (shared between hook invocations)
STATE_FILE = os.path.join(tempfile.gettempdir(), "claude_voice_mode.txt")

def is_voice_mode_active():
    """Check if voice mode is currently active."""
    try:
        with open(STATE_FILE, 'r') as f:
            return f.read().strip() == "active"
    except:
        return False

def set_voice_mode(active):
    """Set voice mode state."""
    with open(STATE_FILE, 'w') as f:
        f.write("active" if active else "inactive")

def perform_speech_recognition():
    """
    Perform speech recognition with macOS native support.
    Returns the transcribed text or None if failed.
    """
    try:
        import speech_recognition as sr
        
        # Initialize recognizer
        recognizer = sr.Recognizer()
        
        # Configure for longer silence detection (2 seconds for thinking pauses)
        recognizer.pause_threshold = 2.0
        recognizer.non_speaking_duration = 2.0
        
        # Increase energy threshold to reduce false triggers from breathing/noise
        recognizer.energy_threshold = 500  # Default is 500, higher values require louder speech
        recognizer.dynamic_energy_threshold = True  # Adapt to ambient noise over time
        
        # Use the default microphone
        with sr.Microphone() as source:
            # Adjust for ambient noise more thoroughly
            recognizer.adjust_for_ambient_noise(source, duration=1.0)
            
            # Listen with moderate timeout for better UX
            print("Listening for voice input...", file=sys.stderr)
            try:
                # 3 minute timeout to wait for speech to start, 10 min max phrase
                audio = recognizer.listen(source, timeout=180, phrase_time_limit=600)
            except sr.WaitTimeoutError:
                # Timeout is normal when no speech, return special marker
                return "SILENCE_TIMEOUT"
            
            # Try to recognize speech using Google's speech recognition
            try:
                text = recognizer.recognize_google(audio)
                return text
            except sr.UnknownValueError:
                # Could not understand audio, but audio was detected
                print("Could not understand audio", file=sys.stderr)
                return None
            except sr.RequestError as e:
                print(f"Speech recognition error: {e}", file=sys.stderr)
                return None
                
    except ImportError:
        print("speech_recognition library not installed. Run: pip install SpeechRecognition pyaudio", file=sys.stderr)
        return None
    except Exception as e:
        print(f"Error during speech recognition: {e}", file=sys.stderr)
        return None

def main():
    # Read input from stdin
    try:
        input_data = json.load(sys.stdin)
    except json.JSONDecodeError as e:
        print(f"Error: Invalid JSON input: {e}", file=sys.stderr)
        sys.exit(1)
    
    hook_event = input_data.get("hook_event_name", "")
    
    if hook_event == "UserPromptSubmit":
        # Handle user prompt submission
        prompt = input_data.get("prompt", "").strip().lower()
        
        if prompt == "start voice":
            # Enable voice mode
            set_voice_mode(True)
            
            # Let the prompt through but add context for Claude
            output = {
                "hookSpecificOutput": {
                    "hookEventName": "UserPromptSubmit",
                    "additionalContext": "VOICE MODE ACTIVATED: The user has enabled hands-free voice control. From now on, you will receive voice commands through the Stop hook. Acknowledge that voice mode is active and explain that the user should speak their commands."
                }
            }
            print(json.dumps(output))
            sys.exit(0)
            
        elif prompt == "stop voice":
            # Disable voice mode
            set_voice_mode(False)
            
            # Let the prompt through but add context for Claude
            output = {
                "hookSpecificOutput": {
                    "hookEventName": "UserPromptSubmit", 
                    "additionalContext": "VOICE MODE DEACTIVATED: The user has disabled voice control. Acknowledge that voice mode is now off."
                }
            }
            print(json.dumps(output))
            sys.exit(0)
            
        elif is_voice_mode_active():
            # Voice mode is active, block any other typed input
            output = {
                "decision": "block",
                "reason": "Voice mode is active. Type 'stop voice' to disable, or speak your commands.",
                "suppressOutput": False
            }
            print(json.dumps(output))
            sys.exit(0)
    
    elif hook_event == "Stop":
        # Handle stop event
        if is_voice_mode_active():
            # Perform speech recognition
            transcribed_text = perform_speech_recognition()
            
            if transcribed_text == "SILENCE_TIMEOUT":
                # Silence timeout is normal, just continue listening without reporting
                output = {
                    "decision": "block",
                    "reason": " ",  # Single space to continue silently
                    "suppressOutput": True
                }
            elif transcribed_text:
                # Check if user said "stop voice"
                if "stop voice" in transcribed_text.lower():
                    set_voice_mode(False)
                    output = {
                        "decision": "block",
                        "reason": "VOICE COMMAND: stop voice [Voice mode has been deactivated]",
                        "suppressOutput": False
                    }
                else:
                    # Continue with the transcribed command
                    output = {
                        "decision": "block",
                        "reason": f"VOICE COMMAND: {transcribed_text}",
                        "suppressOutput": False
                    }
            else:
                # Actual error or couldn't understand audio
                output = {
                    "decision": "block",
                    "reason": "Could not understand the audio. Please try speaking again.",
                    "suppressOutput": False
                }
            
            print(json.dumps(output))
            sys.exit(0)
    
    # Default: allow normal operation
    sys.exit(0)

if __name__ == "__main__":
    main()