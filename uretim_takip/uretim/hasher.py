"""Şifre saklama (2026-12-02, hız): PythonAnywhere'in yavaş işlemcisinde Django 5.2'nin 1.000.000 turluk PBKDF2'si
girişi 7–8 saniye bekletiyordu. 300.000 tur (OWASP'ın eski önerisi düzeyinde) → giriş ~2 sn. Django eski şifreyi bir
sonraki girişte bu sayıyla yeniden saklar."""

from django.contrib.auth.hashers import PBKDF2PasswordHasher


class HizliPBKDF2(PBKDF2PasswordHasher):
    iterations = 300_000
