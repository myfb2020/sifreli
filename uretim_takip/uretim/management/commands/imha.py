"""Saklama süresi dolan verileri siler (KVKK). Sunucuda gece yedeğinden sonra çalışır: python manage.py imha"""

from django.core.management.base import BaseCommand

from uretim import kvkk


class Command(BaseCommand):
    help = "Saklama süresi dolan verileri siler / anonimleştirir (KVKK)."

    def handle(self, *args, **opts):
        sonuc = kvkk.imha()
        self.stdout.write("KVKK silme: " + ", ".join(f"{ne} {adet}" for ne, adet in sonuc.items()))
