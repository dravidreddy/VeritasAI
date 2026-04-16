"""
Whisper AI transcription service for audio-to-text conversion.
"""
import os
import logging
from typing import Optional, Tuple
import whisper
import numpy as np

from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

# Global model instance (loaded once)
_whisper_model = None


def get_whisper_model():
    """Get or load the Whisper model (singleton pattern)."""
    global _whisper_model
    
    if _whisper_model is None:
        logger.info(f"Loading Whisper model: {settings.whisper_model}")
        _whisper_model = whisper.load_model(settings.whisper_model)
        logger.info("Whisper model loaded successfully")
    
    return _whisper_model


class WhisperService:
    """Service for transcribing audio using OpenAI Whisper."""
    
    def __init__(self):
        self.model = get_whisper_model()
    
    async def transcribe_audio(
        self,
        audio_path: str,
        language: Optional[str] = None
    ) -> Tuple[str, float, str]:
        """
        Transcribe audio file to text.
        
        Args:
            audio_path: Path to the audio file (WAV format)
            language: Optional language code (e.g., 'en', 'hi')
        
        Returns:
            Tuple of (transcribed_text, confidence, detected_language)
        """
        try:
            if not os.path.exists(audio_path):
                raise FileNotFoundError(f"Audio file not found: {audio_path}")
            
            # Transcribe with Whisper
            options = {}
            if language:
                options["language"] = language
            
            result = self.model.transcribe(audio_path, **options)
            
            # Extract results
            text = result.get("text", "").strip()
            detected_language = result.get("language", "unknown")
            
            # Calculate confidence from segments
            confidence = self._calculate_confidence(result.get("segments", []))
            
            logger.info(
                f"Transcription complete: {len(text)} chars, "
                f"confidence: {confidence:.2f}, language: {detected_language}"
            )
            
            return text, confidence, detected_language
            
        except Exception as e:
            logger.error(f"Transcription failed: {e}")
            raise TranscriptionError(f"Failed to transcribe audio: {e}")
    
    def _calculate_confidence(self, segments: list) -> float:
        """Calculate average confidence from segments."""
        if not segments:
            return 0.0
        
        # Whisper provides 'no_speech_prob' - lower is better
        # We convert to confidence score
        confidences = []
        for segment in segments:
            no_speech_prob = segment.get("no_speech_prob", 0.5)
            # Convert to confidence (1 - no_speech_prob)
            confidence = 1 - no_speech_prob
            confidences.append(max(0, min(1, confidence)))
        
        return sum(confidences) / len(confidences) if confidences else 0.0
    
    async def detect_language(self, audio_path: str) -> str:
        """Detect the language of an audio file."""
        try:
            # Load audio
            audio = whisper.load_audio(audio_path)
            audio = whisper.pad_or_trim(audio)
            
            # Make log-Mel spectrogram
            mel = whisper.log_mel_spectrogram(audio).to(self.model.device)
            
            # Detect language
            _, probs = self.model.detect_language(mel)
            detected = max(probs, key=probs.get)
            
            return detected
        except Exception as e:
            logger.error(f"Language detection failed: {e}")
            return "unknown"
    
    def get_audio_duration(self, audio_path: str) -> float:
        """Get duration of audio file in seconds."""
        try:
            import soundfile as sf
            info = sf.info(audio_path)
            return info.duration
        except Exception as e:
            logger.warning(f"Could not get audio duration: {e}")
            return 0.0


class TranscriptionError(Exception):
    """Custom exception for transcription errors."""
    pass


# Singleton instance
_whisper_service: Optional[WhisperService] = None


def get_whisper_service() -> WhisperService:
    """Get singleton WhisperService instance."""
    global _whisper_service
    
    if _whisper_service is None:
        _whisper_service = WhisperService()
    
    return _whisper_service
