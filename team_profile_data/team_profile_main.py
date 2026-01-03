"""
NBA Team Profile Data Pipeline - Main Runner
=============================================

Bu script:
1. team_profile_scraper.py çalıştırır → JSON günceller (opsiyonel)
2. team_profile_opp_scraper.py çalıştırır → JSON günceller (opsiyonel)
3. Her iki JSON'ı Supabase'e upsert eder (opsiyonel)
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
import sys
from pathlib import Path

# Add root directory to sys.path to import config
sys.path.append(str(Path(__file__).resolve().parent.parent))

from config import Config

# Logging ayarları
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)



class TeamProfilePipeline:
    """Team Profile Data Pipeline"""
    
    def __init__(self):
        """Pipeline başlat"""
        self.supabase = None
        
    def run_scraper(self, scraper_name: str) -> bool:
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
    
            if result.returncode == 0:
                logger.info(f"✅ {scraper_name} başarıyla tamamlandı")
                return True
            else:
                logger.error(f"❌ {scraper_name} hata verdi:")
                logger.error(result.stderr)
                return False
    
        except Exception as e:
            logger.error(f"❌ {scraper_name} çalıştırma hatası: {e}")
            import traceback
            traceback.print_exc()
            return False

    def load_json(self, json_path: str) -> list:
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

    def get_supabase_client(self) -> Client:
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
    
    def normalize_keys_for_supabase(self, data: list) -> list:
        """JSON key'lerini Supabase kolon isimlerine dönüştür"""
        normalized_data = []
    
        for record in data:
            normalized_record = {}
            for key, value in record.items():
                normalized_key = key.lower()
                normalized_record[normalized_key] = value
            normalized_data.append(normalized_record)
    
        return normalized_data
    
    def upsert_to_supabase(self, client: Client, table_name: str, data: list) -> bool:
        """Verileri Supabase'e upsert et"""
        if not data:
            logger.warning(f"⚠️ {table_name} için veri yok, upsert atlanıyor")
            return True
    
        logger.info(f"\n{'=' * 80}")
        logger.info(f"📤 {table_name} tablosuna upsert başlıyor...")
        logger.info(f"   Toplam kayıt: {len(data)}")
        logger.info(f"{'=' * 80}")
    
        try:
            # JSON key'lerini normalize et (lowercase)
            normalized_data = self.normalize_keys_for_supabase(data)
    
            # Supabase upsert
            response = client.table(table_name).upsert(normalized_data).execute()
    
            logger.info(f"✅ {table_name} tablosuna {len(data)} kayıt upsert edildi")
            logger.info(f"   Upsert mantığı: Yeni kayıt eklendi veya mevcut güncellendi")
            return True
    
        except Exception as e:
            logger.error(f"❌ {table_name} upsert hatası: {e}")
            import traceback
            traceback.print_exc()
            return False

    def run(self) -> bool:
        """Ana pipeline - tüm adımları sırayla çalıştır"""
        start_time = datetime.now()
    
        logger.info("\n" + "=" * 80)
        logger.info("🏀 NBA TEAM PROFILE DATA PIPELINE BAŞLIYOR")
        logger.info("=" * 80)
        logger.info(f"⚙️ RUN_SCRAPERS: {Config.RUN_TEAM_SCRAPERS}")
        logger.info(f"⚙️ UPLOAD_TO_SUPABASE: {Config.UPLOAD_TO_SUPABASE}")
        logger.info("=" * 80 + "\n")
    
        # ========================================
        # 1. SCRAPER'LARI ÇALIŞTIR (Opsiyonel)
        # ========================================
        if Config.RUN_TEAM_SCRAPERS:
            logger.info("📊 ADIM 1: Scraper'ları Çalıştırma")
            logger.info("-" * 80)
    
            # Team Profile Scraper
            if not self.run_scraper(str(Config.DIR_TEAM_PROFILE / 'team_profile_scraper.py')):
                logger.error("❌ Team Profile Scraper başarısız, pipeline durduruluyor")
                return False
    
            # Team Opponent Profile Scraper
            if not self.run_scraper(str(Config.DIR_TEAM_PROFILE / 'team_profile_opp_scraper.py')):
                logger.error("❌ Team Opponent Profile Scraper başarısız, pipeline durduruluyor")
                return False
    
            logger.info("\n✅ Tüm scraper'lar başarıyla tamamlandı\n")
        else:
            logger.info("⏭️ ADIM 1: Scraper'lar ATLANILDI (RUN_SCRAPERS=False)")
            logger.info("-" * 80 + "\n")
    
        # ========================================
        # 2. JSON DOSYALARINI OKU
        # ========================================
        logger.info("📂 ADIM 2: JSON Dosyalarını Okuma")
        logger.info("-" * 80)
    
        team_profiles_data = self.load_json(Config.FILE_TEAM_PROFILES_JSON)
        team_opp_profiles_data = self.load_json(Config.FILE_TEAM_OPP_PROFILES_JSON)
    
        if not team_profiles_data and not team_opp_profiles_data:
            logger.error("❌ Hiç veri bulunamadı, pipeline durduruluyor")
            return False
    
        logger.info("\n✅ JSON dosyaları başarıyla yüklendi\n")
    
        # ========================================
        # 3. SUPABASE'E UPSERT (Opsiyonel)
        # ========================================
        if Config.UPLOAD_TO_SUPABASE:
            logger.info("🗄️ ADIM 3: Supabase'e Upsert")
            logger.info("-" * 80)
    
            try:
                # Supabase client oluştur
                supabase = self.get_supabase_client()
    
                # Team Profiles upsert
                if team_profiles_data:
                    if not self.upsert_to_supabase(
                        supabase,
                        Config.TABLE_TEAM_PROFILES,
                        team_profiles_data
                    ):
                        logger.error("❌ Team Profiles upsert başarısız")
                        return False
    
                # Team Opponent Profiles upsert
                if team_opp_profiles_data:
                    if not self.upsert_to_supabase(
                        supabase,
                        Config.TABLE_TEAM_OPP_PROFILES,
                        team_opp_profiles_data
                    ):
                        logger.error("❌ Team Opponent Profiles upsert başarısız")
                        return False
    
                logger.info("\n✅ Tüm veriler Supabase'e başarıyla upsert edildi\n")
    
            except Exception as e:
                logger.error(f"❌ Supabase işlemleri sırasında hata: {e}")
                return False
        else:
            logger.info("⏭️ ADIM 3: Supabase Upload ATLANILDI (UPLOAD_TO_SUPABASE=False)")
            logger.info("-" * 80)
            logger.info("💾 Veriler sadece JSON dosyalarında saklandı\n")
    
        # ========================================
        # 4. ÖZET
        # ========================================
        end_time = datetime.now()
        duration = (end_time - start_time).total_seconds()
    
        logger.info("\n" + "=" * 80)
        logger.info("🎉 PIPELINE BAŞARIYLA TAMAMLANDI")
        logger.info("=" * 80)
        logger.info(f"📊 Team Profiles: {len(team_profiles_data)} kayıt")
        logger.info(f"📊 Team Opponent Profiles: {len(team_opp_profiles_data)} kayıt")
        logger.info(f"⏱️ Toplam süre: {duration:.2f} saniye")
    
        if Config.RUN_TEAM_SCRAPERS:
            logger.info(f"✅ Scraper'lar çalıştırıldı")
        else:
            logger.info(f"⏭️ Scraper'lar atlandı")
    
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
        pipeline = TeamProfilePipeline()
        success = pipeline.run()
        sys.exit(0 if success else 1)
    except KeyboardInterrupt:
        logger.warning("\n⚠️ Pipeline kullanıcı tarafından durduruldu")
        sys.exit(1)
    except Exception as e:
        logger.error(f"\n❌ Beklenmeyen hata: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)