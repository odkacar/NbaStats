"""
NBA Player Profile Data Pipeline - Main Runner
===============================================

Bu script:
1. player_profile_scraper_api.py çalıştırır → JSON günceller (opsiyonel)
2. JSON'u okur
3. Supabase'e upsert eder (player_id bazlı) (opsiyonel)
"""

import os
import sys
import json
import logging
from pathlib import Path
from datetime import datetime
from supabase import create_client, Client
from dotenv import load_dotenv

# .env dosyasını yükle
load_dotenv()

# Logging ayarları
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


# ============================================================================
# 📋 KONFIGÜRASYON
# ============================================================================
class Config:
    """Main pipeline ayarları"""

    # ========================================
    # PIPELINE KONTROL FLAG'LERİ
    # ========================================
    RUN_SCRAPER = False          # True: Scraper'ı çalıştır | False: Sadece JSON'u oku
    UPLOAD_TO_SUPABASE = True   # True: Supabase'e yükle | False: Sadece JSON'da bırak

    # JSON dosya yolu
    PLAYER_PROFILES_JSON = 'nba_player_profiles.json'

    # Supabase bağlantı bilgileri
    SUPABASE_URL = os.getenv("SUPABASE_URL")
    SUPABASE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY")

    # Supabase tablo ismi
    PLAYER_PROFILES_TABLE = 'nba_player_profiles'

    # Scraper dosya yolu
    PLAYER_PROFILE_SCRAPER = 'player_profile_scraper.py'

    # Batch size
    BATCH_SIZE = 100


# ============================================================================
# 🏃 SCRAPER ÇALIŞTIRMA
# ============================================================================
def run_scraper(scraper_name: str) -> bool:
    """Bir scraper dosyasını çalıştır"""
    logger.info(f"\n{'=' * 80}")
    logger.info(f"🚀 {scraper_name} çalıştırılıyor...")
    logger.info(f"{'=' * 80}\n")

    try:
        import subprocess
        result = subprocess.run(
            [sys.executable, scraper_name],
            capture_output=True,
            text=True
        )

        # Output'u göster
        if result.stdout:
            print(result.stdout)

        if result.returncode == 0:
            logger.info(f"✅ {scraper_name} başarıyla tamamlandı")
            return True
        else:
            logger.error(f"❌ {scraper_name} hata verdi:")
            if result.stderr:
                logger.error(result.stderr)
            return False

    except Exception as e:
        logger.error(f"❌ {scraper_name} çalıştırma hatası: {e}")
        import traceback
        traceback.print_exc()
        return False


# ============================================================================
# 📂 JSON OKUMA
# ============================================================================
def load_json(json_path: str) -> list:
    """JSON dosyasını oku ve list olarak döndür"""
    try:
        if not Path(json_path).exists():
            logger.warning(f"⚠️ JSON dosyası bulunamadı: {json_path}")
            return []

        with open(json_path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        logger.info(f"📂 {json_path} yüklendi: {len(data)} kayıt")
        return data

    except Exception as e:
        logger.error(f"❌ JSON okuma hatası ({json_path}): {e}")
        return []


# ============================================================================
# 🗄️ SUPABASE İŞLEMLERİ
# ============================================================================
def get_supabase_client() -> Client:
    """Supabase client oluştur"""
    try:
        url = Config.SUPABASE_URL
        key = Config.SUPABASE_KEY

        # Environment variable kontrolü
        if not url or not key:
            raise ValueError(
                "⚠️ Supabase bağlantı bilgileri eksik!\n"
                "Environment variables ayarlayın:\n"
                "  export SUPABASE_URL='https://your-project.supabase.co'\n"
                "  export SUPABASE_SERVICE_ROLE_KEY='your-service-role-key'\n\n"
                "Şu anki değerler:\n"
                f"  SUPABASE_URL: {url or 'AYARLANMAMIŞ'}\n"
                f"  SUPABASE_SERVICE_ROLE_KEY: {'AYARLANMIŞ' if key else 'AYARLANMAMIŞ'}"
            )

        client = create_client(url, key)
        logger.info("✅ Supabase bağlantısı kuruldu")
        return client

    except Exception as e:
        logger.error(f"❌ Supabase bağlantı hatası: {e}")
        raise


def normalize_keys_for_supabase(data: list) -> list:
    """
    JSON key'lerini Supabase kolon isimlerine dönüştür

    JSON'dan: player_id, player_name, height_cm, etc.
    Supabase'e: zaten lowercase, değişiklik yok
    """
    # Bu datada zaten lowercase olduğu için doğrudan döndür
    return data


def upsert_to_supabase(client: Client, table_name: str, data: list) -> bool:
    """
    Verileri Supabase'e upsert et

    Upsert Mantığı:
    - player_id YOKSA → INSERT (yeni kayıt ekle)
    - player_id VARSA → UPDATE (mevcut kaydı güncelle)

    Args:
        client: Supabase client
        table_name: Tablo ismi
        data: Kayıt listesi

    Returns:
        bool: Başarılı ise True
    """
    if not data:
        logger.warning(f"⚠️ {table_name} için veri yok, upsert atlanıyor")
        return True

    logger.info(f"\n{'=' * 80}")
    logger.info(f"📤 {table_name} tablosuna upsert başlıyor...")
    logger.info(f"   Toplam kayıt: {len(data)}")
    logger.info(f"{'=' * 80}")

    try:
        # Batch halinde upsert
        batch_size = Config.BATCH_SIZE
        total_uploaded = 0

        for i in range(0, len(data), batch_size):
            batch = data[i:i + batch_size]

            # Supabase upsert - player_id primary key olduğu için otomatik upsert
            response = client.table(table_name).upsert(batch).execute()

            total_uploaded += len(batch)
            logger.info(f"   ✅ {total_uploaded}/{len(data)} kayıt upsert edildi")

        logger.info(f"✅ {table_name} tablosuna {len(data)} kayıt upsert edildi")
        logger.info(f"   Upsert mantığı: player_id bazlı (yeni eklendi veya mevcut güncellendi)")
        return True

    except Exception as e:
        logger.error(f"❌ {table_name} upsert hatası: {e}")
        import traceback
        traceback.print_exc()
        return False


# ============================================================================
# 🎯 MAIN PIPELINE
# ============================================================================
def main():
    """Ana pipeline - tüm adımları sırayla çalıştır"""
    start_time = datetime.now()

    logger.info("\n" + "=" * 80)
    logger.info("🏀 NBA PLAYER PROFILE DATA PIPELINE BAŞLIYOR")
    logger.info("=" * 80)
    logger.info(f"⚙️ RUN_SCRAPER: {Config.RUN_SCRAPER}")
    logger.info(f"⚙️ UPLOAD_TO_SUPABASE: {Config.UPLOAD_TO_SUPABASE}")
    logger.info("=" * 80 + "\n")

    # ========================================
    # 1. SCRAPER ÇALIŞTIR (Opsiyonel)
    # ========================================
    if Config.RUN_SCRAPER:
        logger.info("📊 ADIM 1: Scraper Çalıştırma")
        logger.info("-" * 80)

        if not run_scraper(Config.PLAYER_PROFILE_SCRAPER):
            logger.error("❌ Player Profile Scraper başarısız, pipeline durduruluyor")
            return False

        logger.info("\n✅ Scraper başarıyla tamamlandı\n")
    else:
        logger.info("⏭️ ADIM 1: Scraper ATLANILDI (RUN_SCRAPER=False)")
        logger.info("-" * 80 + "\n")

    # ========================================
    # 2. JSON DOSYASINI OKU
    # ========================================
    logger.info("📂 ADIM 2: JSON Dosyasını Okuma")
    logger.info("-" * 80)

    player_profiles_data = load_json(Config.PLAYER_PROFILES_JSON)

    if not player_profiles_data:
        logger.error("❌ Hiç veri bulunamadı, pipeline durduruluyor")
        return False

    logger.info("\n✅ JSON dosyası başarıyla yüklendi\n")

    # ========================================
    # 3. SUPABASE'E UPSERT (Opsiyonel)
    # ========================================
    if Config.UPLOAD_TO_SUPABASE:
        logger.info("🗄️ ADIM 3: Supabase'e Upsert")
        logger.info("-" * 80)

        try:
            # Supabase client oluştur
            supabase = get_supabase_client()

            # Player Profiles upsert
            if not upsert_to_supabase(
                supabase,
                Config.PLAYER_PROFILES_TABLE,
                player_profiles_data
            ):
                logger.error("❌ Player Profiles upsert başarısız")
                return False

            logger.info("\n✅ Tüm veriler Supabase'e başarıyla upsert edildi\n")

        except Exception as e:
            logger.error(f"❌ Supabase işlemleri sırasında hata: {e}")
            return False
    else:
        logger.info("⏭️ ADIM 3: Supabase Upload ATLANILDI (UPLOAD_TO_SUPABASE=False)")
        logger.info("-" * 80)
        logger.info("💾 Veriler sadece JSON dosyasında saklandı\n")

    # ========================================
    # 4. ÖZET
    # ========================================
    end_time = datetime.now()
    duration = (end_time - start_time).total_seconds()

    logger.info("\n" + "=" * 80)
    logger.info("🎉 PIPELINE BAŞARIYLA TAMAMLANDI")
    logger.info("=" * 80)
    logger.info(f"📊 Player Profiles: {len(player_profiles_data)} kayıt")
    logger.info(f"⏱️ Toplam süre: {duration:.2f} saniye")

    if Config.RUN_SCRAPER:
        logger.info(f"✅ Scraper çalıştırıldı")
    else:
        logger.info(f"⏭️ Scraper atlandı")

    if Config.UPLOAD_TO_SUPABASE:
        logger.info(f"✅ Veriler Supabase'e yüklendi")
    else:
        logger.info(f"💾 Veriler sadece JSON'da saklandı")

    logger.info("=" * 80 + "\n")

    return True


# ============================================================================
# 🏃 ÇALIŞTIR
# ============================================================================
if __name__ == "__main__":
    try:
        success = main()
        sys.exit(0 if success else 1)
    except KeyboardInterrupt:
        logger.warning("\n⚠️ Pipeline kullanıcı tarafından durduruldu")
        sys.exit(1)
    except Exception as e:
        logger.error(f"\n❌ Beklenmeyen hata: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)