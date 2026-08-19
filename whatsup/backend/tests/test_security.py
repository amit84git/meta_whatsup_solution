import pytest
from app.security import WebhookSignatureValidator, EncryptionManager, JWTManager
import hmac
import hashlib
import json


class TestWebhookSignatureValidator:
    """Test webhook signature validation"""

    def test_valid_signature(self):
        """Test valid webhook signature"""
        app_secret = "test_secret"
        payload = json.dumps({"test": "data"})

        expected_hash = hmac.new(
            app_secret.encode(),
            payload.encode(),
            hashlib.sha256,
        ).hexdigest()

        signature = f"sha256={expected_hash}"

        validator = WebhookSignatureValidator()
        assert validator.validate_signature(payload, signature, app_secret) is True

    def test_invalid_signature(self):
        """Test invalid webhook signature"""
        app_secret = "test_secret"
        payload = json.dumps({"test": "data"})
        signature = "sha256=invalid_hash"

        validator = WebhookSignatureValidator()
        assert validator.validate_signature(payload, signature, app_secret) is False

    def test_malformed_signature(self):
        """Test malformed signature format"""
        validator = WebhookSignatureValidator()
        assert validator.validate_signature("payload", "invalid_format", "secret") is False


class TestEncryptionManager:
    """Test encryption and decryption"""

    def test_encrypt_decrypt_roundtrip(self):
        """Test that encrypted data can be decrypted"""
        from cryptography.fernet import Fernet
        import base64

        # Generate a valid key
        key = base64.urlsafe_b64encode(Fernet.generate_key())
        
        # Mock the EncryptionManager with the valid key
        import app.security
        original_key = app.security.settings.fernet_key
        try:
            app.security.settings.fernet_key = key
            manager = EncryptionManager()
            
            original_text = "test_access_token_12345"
            encrypted = manager.encrypt(original_text)
            decrypted = manager.decrypt(encrypted)
            
            assert decrypted == original_text
        finally:
            app.security.settings.fernet_key = original_key


class TestJWTManager:
    """Test JWT token creation and validation"""

    def test_create_and_decode_token(self):
        """Test creating and decoding JWT tokens"""
        jwt_manager = JWTManager()
        
        token_data = {
            "tenant_id": "test-tenant-123",
            "agent_id": "test-agent-456",
        }
        
        token = jwt_manager.create_token(token_data)
        decoded = jwt_manager.decode_token(token)
        
        assert decoded["tenant_id"] == "test-tenant-123"
        assert decoded["agent_id"] == "test-agent-456"

    def test_invalid_token_raises_error(self):
        """Test that invalid token raises error"""
        jwt_manager = JWTManager()
        
        with pytest.raises(ValueError):
            jwt_manager.decode_token("invalid.token.here")
