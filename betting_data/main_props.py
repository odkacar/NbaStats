# betting_data/main_props.py
"""
NBA Player Props Pipeline
==========================

3 aşamalı pipeline:
1. Odds Scraper → CSV'ye kaydet (API'den veri çek)
2. Processor → JSON'a kaydet (CSV → JSON, game_id ve player_id eşleştir)
3. Uploader → Supabase'e yükle
"""


# ============================================================================
# ⚙️ KONFİGÜRASYON
# ============================================================================

import sys
from pathlib import Path

# Add root directory to sys.path to import config
sys.path.append(str(Path(__file__).resolve().parent.parent))

from config import Config

# Logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class PropsPipeline:
    """NBA Player Props tam pipeline"""

    def __init__(self):
        """
        Pipeline başlat
        """
        self.base_dir = Path(__file__).parent

        # Dosya yolları
        # self.csv_path ve self.json_path yerine Config.FILE_PROPS_CSV kullanılıyor


        # Maç yoksa flag
        self.no_games_today = False

        # Supabase
        self.supabase_client = None


        if Config.UPLOAD_TO_SUPABASE and Config.SUPABASE_URL and Config.SUPABASE_KEY:
            try:
                self.supabase_client = create_client(Config.SUPABASE_URL, Config.SUPABASE_KEY)
                logger.info("✅ Supabase bağlantısı kuruldu")
            except Exception as e:
                logger.error(f"❌ Supabase bağlantı hatası: {e}")

    def run_odds_scraper(self) -> bool:
        """AŞAMA 1: Odds Scraper çalıştır"""
        logger.info("\n" + "=" * 80)
        logger.info("AŞAMA 1: ODDS SCRAPER (API'DEN VERİ ÇEK)")
        logger.info("=" * 80)

        try:
            from odds_scraper import NBAPlayerPropsScraper

            scraper = NBAPlayerPropsScraper()
            filepath = scraper.run_full_scrape()

            if filepath:
                logger.info(f"✅ Scraping tamamlandı: {filepath}")
                self.no_games_today = False
                return True
            else:
                # Maç yoksa bu bir hata DEĞİL, normal durum
                logger.info("ℹ️ Bugün maç yok - pipeline başarılı sayılacak")
                self.no_games_today = True
                return True  # Başarılı olarak işaretle

        except Exception as e:
            logger.error(f"❌ Scraping hatası: {e}")
            import traceback
            traceback.print_exc()
            return False

    def run_processor(self) -> bool:
        """AŞAMA 2: Processor çalıştır (CSV → JSON)"""
        logger.info("\n" + "=" * 80)
        logger.info("AŞAMA 2: PROCESSOR (CSV → JSON, ID EŞLEŞTİRME)")
        logger.info("=" * 80)
        logger.info(f"📋 Mode: {Config.BETTING_PROCESSOR_MODE.upper()}")

        try:
            from betting_processor import process_betting_csv

            # PROCESSOR_MODE'a göre incremental ayarını belirle
            incremental = (Config.BETTING_PROCESSOR_MODE == 'incremental')

            output = process_betting_csv(
                input_csv=str(self.csv_path),
                output_json=str(self.json_path),
                incremental=incremental
            )

            if output:
                logger.info(f"✅ Processing tamamlandı: {output}")
                return True
            else:
                logger.error("❌ Processing başarısız")
                return False

        except Exception as e:
            logger.error(f"❌ Processing hatası: {e}")
            import traceback
            traceback.print_exc()
            return False

    def upload_to_supabase(self) -> bool:
        """AŞAMA 3: Supabase'e yükle"""
        logger.info("\n" + "=" * 80)
        logger.info("AŞAMA 3: SUPABASE'E UPLOAD")
        logger.info("=" * 80)
        logger.info(f"📋 Mode: {Config.BETTING_UPLOAD_MODE.upper()}")

        if not self.supabase_client:
            logger.error("❌ Supabase bağlantısı yok!")
            return False

        if not self.json_path.exists():
            logger.error(f"❌ JSON bulunamadı: {self.json_path}")
            return False

        try:
            # JSON'u oku
            with open(self.json_path, 'r', encoding='utf-8') as f:
                data = json.load(f)

            props = data.get('props', [])
            logger.info(f"📂 JSON'da {len(props)} prop var")

            if Config.BETTING_UPLOAD_MODE == 'replace':
                return self._upload_replace_mode(props)
            elif Config.BETTING_UPLOAD_MODE == 'full':
                return self._upload_full_mode(props)
            else:  # incremental
                return self._upload_incremental_mode(props)

        except Exception as e:
            logger.error(f"❌ Upload hatası: {e}")
            import traceback
            traceback.print_exc()
            return False

    def _upload_incremental_mode(self, props: list) -> bool:
        """Incremental upload - Sadece yeni kayıtları yükle"""
        logger.info("🔍 Mevcut kayıtlar kontrol ediliyor...")

        # Cutoff tarihini hesapla
        cutoff_date = (datetime.now() - timedelta(days=Config.BETTING_CHECK_DAYS)).strftime('%Y-%m-%d')
        logger.info(f"📅 Kontrol aralığı: {cutoff_date} ve sonrası")

        # JSON'dan sadece cutoff_date ve sonrası olan kayıtları al
        filtered_props = [
            prop for prop in props
            if prop.get('game_date') and prop.get('game_date') >= cutoff_date
        ]

        skipped_old = len(props) - len(filtered_props)
        if skipped_old > 0:
            logger.info(f"🗓️  {skipped_old} eski kayıt atlandı (cutoff: {cutoff_date})")

        logger.info(f"📂 JSON'da {len(filtered_props)} kayıt işlenecek")

        # Supabase'den mevcut kayıtları al (aynı cutoff ile)
        existing_keys = self._get_existing_props()
        logger.info(f"   📊 Supabase'de {len(existing_keys)} kayıt var")

        # Yeni kayıtları filtrele
        new_props = []
        skipped_duplicate = 0

        for prop in filtered_props:
            # YENİ UNIQUE KEY: (game_id, game_date, player_name, prop_type, line, side)
            key = (
                prop.get('game_id'),
                prop.get('game_date'),
                prop.get('player_name'),
                prop.get('prop_type'),
                float(prop['line']) if prop.get('line') is not None else None,
                prop.get('side')
            )

            if key not in existing_keys:
                new_props.append(self._prepare_record(prop))
            else:
                skipped_duplicate += 1

        if not new_props:
            logger.info("✅ Tüm kayıtlar zaten Supabase'de var")
            return True

        logger.info(f"🆕 {len(new_props)} yeni kayıt, {skipped_duplicate} duplicate atlandı")

        # Batch upload
        return self._batch_insert(new_props)

    def _upload_full_mode(self, props: list) -> bool:
        """Full upload - Tüm JSON'u yükle (duplicate kontrolü ile)"""
        logger.info("📊 Tüm JSON yüklenecek (TARİH FİLTRESİ YOK - duplicate kontrol var)")
        logger.info(f"📂 JSON'da {len(props)} kayıt var")

        # TÜMÜNÜ AL - TARİH FİLTRESİ YOK
        existing_keys = self._get_existing_props_all()
        logger.info(f"   📊 Supabase'de {len(existing_keys)} kayıt var")

        # Yeni kayıtları filtrele
        new_props = []
        skipped = 0

        for prop in props:
            # YENİ UNIQUE KEY: (game_id, game_date, player_name, prop_type, line, side)
            key = (
                prop.get('game_id'),
                prop.get('game_date'),
                prop.get('player_name'),
                prop.get('prop_type'),
                float(prop['line']) if prop.get('line') is not None else None,
                prop.get('side')
            )

            if key not in existing_keys:
                new_props.append(self._prepare_record(prop))
            else:
                skipped += 1

        logger.info(f"📈 Yüklenecek: {len(new_props)}, Zaten var: {skipped}")

        if not new_props:
            logger.info("✅ Tüm kayıtlar zaten Supabase'de var")
            return True

        return self._batch_insert(new_props)

    def _upload_replace_mode(self, props: list) -> bool:
        """Replace upload - TEHLİKELİ! Önce sil, sonra yükle"""
        logger.warning("⚠️ REPLACE MODE - TÜM VERİLER SİLİNECEK!")
        logger.warning("   5 saniye içinde iptal edebilirsiniz (Ctrl+C)...")

        import time
        for i in range(5, 0, -1):
            logger.warning(f"   {i}...")
            time.sleep(1)

        logger.info("🗑️ Mevcut veriler siliniyor...")

        # Son 30 günün verilerini sil
        cutoff = (datetime.now() - timedelta(days=30)).strftime('%Y-%m-%d')
        self.supabase_client.table('nba_player_props') \
            .delete() \
            .gte('game_date', cutoff) \
            .execute()

        logger.info("✅ Veriler silindi")

        # TÜM kayıtları hazırla - TARİH FİLTRESİ YOK
        all_records = [self._prepare_record(prop) for prop in props]

        logger.info(f"📤 {len(all_records)} kayıt yüklenecek")

        return self._batch_insert(all_records)

    def _batch_insert(self, records: list) -> bool:
        """Batch halinde insert yap"""
        uploaded = 0
        batch_size = Config.UPLOAD_BATCH_SIZE

        for i in range(0, len(records), batch_size):
            batch = records[i:i + batch_size]

            try:
                self.supabase_client.table('nba_player_props').insert(batch).execute()
                uploaded += len(batch)
                logger.info(f"   ✅ {uploaded}/{len(records)} yüklendi")
            except Exception as e:
                logger.error(f"   ❌ Batch {i // batch_size + 1} hatası: {e}")
                return False

        logger.info(f"✅ Upload tamamlandı: {uploaded} kayıt")
        return True

    def _get_existing_props(self) -> set:
        """Supabase'deki mevcut prop key'lerini al (pagination ile)"""
        try:
            cutoff = (datetime.now() - timedelta(days=Config.BETTING_CHECK_DAYS)).strftime('%Y-%m-%d')

            existing_keys = set()
            page_size = 1000
            offset = 0

            while True:
                result = self.supabase_client.table('nba_player_props') \
                    .select('game_id,game_date,player_name,prop_type,line,side') \
                    .gte('game_date', cutoff) \
                    .range(offset, offset + page_size - 1) \
                    .execute()

                if not result.data:
                    break

                for row in result.data:
                    # YENİ UNIQUE KEY: (game_id, game_date, player_name, prop_type, line, side)
                    key = (
                        row.get('game_id'),
                        row.get('game_date'),
                        row.get('player_name'),
                        row.get('prop_type'),
                        float(row['line']) if row.get('line') is not None else None,
                        row.get('side')
                    )
                    existing_keys.add(key)

                # Eğer page_size'dan az kayıt gelirse, son sayfa demektir
                if len(result.data) < page_size:
                    break

                offset += page_size
                logger.info(f"   📄 {len(existing_keys)} kayıt yüklendi (pagination devam ediyor...)")

            logger.info(f"   📊 Toplam {len(existing_keys)} kayıt Supabase'den yüklendi")
            return existing_keys

        except Exception as e:
            logger.warning(f"⚠️ Mevcut kayıt kontrolü başarısız: {e}")
            return set()

    def _get_existing_props_all(self) -> set:
        """Supabase'deki TÜMÜ prop key'lerini al (TARİH FİLTRESİ YOK)"""
        try:
            logger.info("   🔍 Supabase'den TÜM kayıtlar çekiliyor...")

            existing_keys = set()
            page_size = 1000
            offset = 0

            while True:
                result = self.supabase_client.table('nba_player_props') \
                    .select('game_id,game_date,player_name,prop_type,line,side') \
                    .range(offset, offset + page_size - 1) \
                    .execute()

                if not result.data:
                    break

                for row in result.data:
                    # YENİ UNIQUE KEY: (game_id, game_date, player_name, prop_type, line, side)
                    key = (
                        row.get('game_id'),
                        row.get('game_date'),
                        row.get('player_name'),
                        row.get('prop_type'),
                        float(row['line']) if row.get('line') is not None else None,
                        row.get('side')
                    )
                    existing_keys.add(key)

                if len(result.data) < page_size:
                    break

                offset += page_size
                if offset % 5000 == 0:  # Her 5000 kayıtta log
                    logger.info(f"   📄 {len(existing_keys)} kayıt yüklendi...")

            logger.info(f"   ✅ Toplam {len(existing_keys)} kayıt Supabase'den yüklendi")
            return existing_keys

        except Exception as e:
            logger.warning(f"⚠️ Mevcut kayıt kontrolü başarısız: {e}")
            return set()

    def _prepare_record(self, prop: dict) -> dict:
        """Supabase formatına çevir"""
        return {
            'game_id': prop.get('game_id'),
            'nba_game_id': prop.get('nba_game_id'),
            'game_date': prop.get('game_date'),
            'game_date_et': prop.get('game_date_et'),
            'commence_time': prop.get('commence_time'),
            'away_team': prop.get('away_team'),
            'home_team': prop.get('home_team'),
            'away_team_short': prop.get('away_team_short'),
            'home_team_short': prop.get('home_team_short'),
            'player_name': prop.get('player_name'),
            'player_id': prop.get('player_id'),
            'prop_type': prop.get('prop_type'),
            'line': float(prop['line']) if prop.get('line') is not None else None,
            'side': prop.get('side'),
            'odds': float(prop['odds']) if prop.get('odds') is not None else None,
            'bookmaker_name': prop.get('bookmaker_name'),
            'bookmaker_key': prop.get('bookmaker_key'),
            'last_update': prop.get('last_update'),
            'created_at': datetime.now().isoformat()
        }

    def run(self):
        """Tüm pipeline'ı çalıştır (Config'e göre)"""
        print("\n" + "=" * 80)
        print("🎯 NBA PLAYER PROPS PIPELINE")
        print("=" * 80)
        print(f"⏰ Başlangıç: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

        # Config özetini göster
        print("\n📋 KONFİGÜRASYON:")
        print(f"   • Scraper: {'✅ Aktif' if Config.RUN_ODDS_SCRAPER else '❌ Kapalı'}")
        print(
            f"   • Processor: {'✅ Aktif' if Config.RUN_BETTING_PROCESSOR else '❌ Kapalı'} (Mode: {Config.BETTING_PROCESSOR_MODE})")
        print(f"   • Upload: {'✅ Aktif' if Config.UPLOAD_TO_SUPABASE else '❌ Kapalı'} (Mode: {Config.BETTING_UPLOAD_MODE})")
        print("=" * 80)

        start_time = datetime.now()

        # AŞAMA 1: Scraping
        if Config.RUN_ODDS_SCRAPER:
            if not self.run_odds_scraper():
                logger.error("❌ Pipeline durdu: Scraping başarısız")
                return False
        else:
            logger.info("\n📌 AŞAMA 1 atlandı (RUN_SCRAPER=False)")

        # AŞAMA 2: Processing
        if Config.RUN_BETTING_PROCESSOR:
            if self.no_games_today:
                logger.info("\n📌 AŞAMA 2 atlandı (Bugün maç yok)")
            elif not self.run_processor():
                logger.error("❌ Pipeline durdu: Processing başarısız")
                return False
        else:
            logger.info("\n📌 AŞAMA 2 atlandı (RUN_PROCESSOR=False)")

        # AŞAMA 3: Upload
        if Config.UPLOAD_TO_SUPABASE:
            if self.no_games_today:
                logger.info("\n📌 AŞAMA 3 atlandı (Bugün maç yok)")
            elif not self.upload_to_supabase():
                logger.error("❌ Pipeline durdu: Upload başarısız")
                return False
        else:
            logger.info("\n📌 AŞAMA 3 atlandı (RUN_UPLOAD=False)")

        # Tamamlandı
        elapsed = (datetime.now() - start_time).total_seconds()

        print("\n" + "=" * 80)
        if self.no_games_today:
            print("✅ PIPELINE TAMAMLANDI (Bugün maç yok)")
        else:
            print("✅ PIPELINE TAMAMLANDI!")
        print(f"⏱️  Süre: {elapsed:.1f} saniye")
        print("=" * 80 + "\n")

        return True


def main():
    """Ana fonksiyon"""
    import argparse

    parser = argparse.ArgumentParser(description='NBA Player Props Pipeline')
    parser.add_argument('--skip-scrape', action='store_true', help='Scraping adımını atla (Config override)')
    parser.add_argument('--skip-process', action='store_true', help='Processing adımını atla (Config override)')
    parser.add_argument('--skip-upload', action='store_true', help='Upload adımını atla (Config override)')

    args = parser.parse_args()

    # Config oluştur
    # Config overrides removed as we use global config now

    # Command line args Config'i override eder
    # Command line args Config'i override eder
    if args.skip_scrape:
        Config.RUN_ODDS_SCRAPER = False
    if args.skip_process:
        Config.RUN_BETTING_PROCESSOR = False
    if args.skip_upload:
        Config.UPLOAD_TO_SUPABASE = False

    # Pipeline çalıştır
    pipeline = PropsPipeline()
    success = pipeline.run()

    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()