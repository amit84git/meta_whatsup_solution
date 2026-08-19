import hmac
import hashlib
import base64
from datetime import datetime, timedelta
from typing import Optional, Dict, Any
import jwt
from cryptography.fernet import Fernet
from app.config import get_settings

settings = get_settings()


class EncryptionManager:
    """Handles encryption/decryption of sensitive data (Meta tokens)"""

    def __init__(self):
        if not settings.fernet_key:
            raise ValueError("FERNET_KEY environment variable not set")
        try:
            # Ensure the key is properly base64 encoded
            self.cipher = Fernet(settings.fernet_key.encode() if isinstance(settings.fernet_key, str) else settings.fernet_key)
        except Exception as e:
            raise ValueError(f"Invalid FERNET_KEY format: {e}")

    def encrypt(self, plaintext: str) -> str:
        """Encrypt a string (e.g., Meta access token)"""
        encrypted = self.cipher.encrypt(plaintext.encode())
        return encrypted.decode()

    def decrypt(self, encrypted_text: str) -> str:
        """Decrypt an encrypted string"""
        try:
            decrypted = self.cipher.decrypt(encrypted_text.encode())
            return decrypted.decode()
        except Exception as e:
            raise ValueError(f"Decryption failed: {e}")


class JWTManager:
    """Handles JWT token creation and validation"""

    @staticmethod
    def create_token(
        data: Dict[str, Any],
        expires_delta: Optional[timedelta] = None,
    ) -> str:
        """Create a JWT token"""
        to_encode = data.copy()
        if expires_delta:
            expire = datetime.utcnow() + expires_delta
        else:
            expire = datetime.utcnow() + timedelta(hours=24)
        to_encode.update({"exp": expire})
        encoded_jwt = jwt.encode(to_encode, settings.secret_key, algorithm="HS256")
        return encoded_jwt

    @staticmethod
    def decode_token(token: str) -> Dict[str, Any]:
        """Decode and validate a JWT token"""
        try:
            payload = jwt.decode(token, settings.secret_key, algorithms=["HS256"])
            return payload
        except jwt.ExpiredSignatureError:
            raise ValueError("Token has expired")
        except jwt.InvalidTokenError:
            raise ValueError("Invalid token")


class WebhookSignatureValidator:
    """Validates Meta webhook signatures"""

    @staticmethod
    def validate_signature(
        payload: str,
        signature: str,
        app_secret: str,
    ) -> bool:
        """
        Validate webhook signature from Meta.
        Meta sends: X-Hub-Signature-256 = sha256=<signature>
        """
        if not signature or not signature.startswith("sha256="):
            return False

        signature_hash = signature.replace("sha256=", "")
        expected_hash = hmac.new(
            app_secret.encode(),
            payload.encode(),
            hashlib.sha256,
        ).hexdigest()

        return hmac.compare_digest(signature_hash, expected_hash)


# Singleton instances
encryption_manager = EncryptionManager()
jwt_manager = JWTManager()
webhook_validator = WebhookSignatureValidator()
