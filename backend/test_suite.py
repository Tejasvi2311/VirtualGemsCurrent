import unittest
import json
import re
import bcrypt
from app import create_app
from routes.auth import ensure_users_table_exists, get_db_connection

class VirtualGemsWhiteBoxTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app()
        self.app.config["TESTING"] = True
        self.app.config["MYSQL_DB"] = "virtualgems"
        self.client = self.app.test_client()

        # Build clean test tables
        with self.app.app_context():
            ensure_users_table_exists()

    def test_01_registration_name_validation(self):
        """White Box: Verify name regex validation patterns."""
        # 1. Test short name (invalid)
        res = self.client.post("/api/register", json={
            "name": "A",
            "email": "valid@example.com",
            "password": "Password123"
        })
        self.assertEqual(res.status_code, 400)
        self.assertIn("Invalid name format", res.get_json()["message"])

        # 2. Test special character name (invalid)
        res = self.client.post("/api/register", json={
            "name": "John123",
            "email": "valid@example.com",
            "password": "Password123"
        })
        self.assertEqual(res.status_code, 400)
        self.assertIn("Invalid name format", res.get_json()["message"])

        # 3. Test correct format (valid)
        res = self.client.post("/api/register", json={
            "name": "Jane Doe",
            "email": f"jane_{self._getCurrentTimestamp()}@example.com",
            "password": "Password123"
        })
        self.assertEqual(res.status_code, 201)

    def test_02_registration_email_validation(self):
        """White Box: Verify email RFC-like format regex."""
        # 1. Test incorrect format (invalid)
        res = self.client.post("/api/register", json={
            "name": "Jane Doe",
            "email": "invalid_email_at_domain",
            "password": "Password123"
        })
        self.assertEqual(res.status_code, 400)
        self.assertIn("Invalid email format", res.get_json()["message"])

    def test_03_registration_password_strength(self):
        """White Box: Verify password complexity enforcement."""
        # 1. Test too short password
        res = self.client.post("/api/register", json={
            "name": "Jane Doe",
            "email": "p1@example.com",
            "password": "123"
        })
        self.assertEqual(res.status_code, 400)
        self.assertIn("Invalid password", res.get_json()["message"])

        # 2. Test password with no numbers
        res = self.client.post("/api/register", json={
            "name": "Jane Doe",
            "email": "p2@example.com",
            "password": "PasswordOnly"
        })
        self.assertEqual(res.status_code, 400)
        self.assertIn("Invalid password", res.get_json()["message"])

        # 3. Test password with no letters
        res = self.client.post("/api/register", json={
            "name": "Jane Doe",
            "email": "p3@example.com",
            "password": "123456789"
        })
        self.assertEqual(res.status_code, 400)
        self.assertIn("Invalid password", res.get_json()["message"])

    def test_04_login_unregistered_username(self):
        """White Box: Verify specific error when login email does not exist in DB."""
        res = self.client.post("/api/login", json={
            "email": "nonexistent_user_email_12345@example.com",
            "password": "Password123"
        })
        self.assertEqual(res.status_code, 401)
        self.assertEqual(res.get_json()["message"], "Invalid username (email not registered)")

    def test_05_login_incorrect_password(self):
        """White Box: Verify specific error on incorrect password for existing user."""
        email = f"user_{self._getCurrentTimestamp()}@example.com"
        # First register
        self.client.post("/api/register", json={
            "name": "Jane Doe",
            "email": email,
            "password": "Password123"
        })
        # Try login with wrong password
        res = self.client.post("/api/login", json={
            "email": email,
            "password": "WrongPassword999"
        })
        self.assertEqual(res.status_code, 401)
        self.assertEqual(res.get_json()["message"], "Invalid password")

    def _getCurrentTimestamp(self):
        import time
        return int(time.time() * 1000)

if __name__ == "__main__":
    unittest.main()
