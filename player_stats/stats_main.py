# main_pipeline.py
import json
import logging
import os
import subprocess
import sys
from pathlib import Path
from datetime import datetime
from supabase import create_client, Client
from typing import List, Dict, Tuple
from dotenv import load_dotenv

# .env dosyasını yükle
load_dotenv()

import sys
from pathlib import Path

# Add root directory to sys.path to import config
sys.path.append(str(Path(__file__).resolve().parent.parent))

from config import Config

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# ============================================================================
# 🚀 PIPELINE
# ============================================================================
class NbaPipeline:
    def __init__(self):
        # Config'i validate et
        Config.validate()


        self.supabase: Client = None

        if Config.UPLOAD_TO_SUPABASE:
            self._init_supabase()

    def _init_supabase(self):
        """Supabase client'ı başlat"""
        try:
            self.supabase = create_client(
                Config.SUPABASE_URL,
                Config.SUPABASE_KEY
            )
            logger.info("✅ Supabase bağlantısı kuruldu")
        except Exception as e:
            logger.error(f"❌ Supabase bağlantı hatası: {e}")
            raise

    def run_scraper(self, script_path: Path, script_name: str) -> bool:
        """Scraper script'ini çalıştır"""
        logger.info(f"\n{'=' * 80}")
        logger.info(f"🚀 {script_name} başlatılıyor...")
        logger.info(f"📁 Dosya: {script_path}")
        logger.info(f"{'=' * 80}\n")

        # Dosya var mı kontrol et
        if not script_path.exists():
            logger.error(f"❌ Dosya bulunamadı: {script_path}")
            return False

        try:
            result = subprocess.run(
                [sys.executable, str(script_path)],
                check=True,
                capture_output=True,
                text=True
            )

            if result.stdout:
                logger.info(result.stdout)

            logger.info(f"✅ {script_name} başarıyla tamamlandı\n")
            return True

        except subprocess.CalledProcessError as e:
            logger.error(f"❌ {script_name} hatası:")
            logger.error(f"Return code: {e.returncode}")
            if e.stdout:
                logger.error(f"STDOUT:\n{e.stdout}")
            if e.stderr:
                logger.error(f"STDERR:\n{e.stderr}")
            return False

    def load_json(self, filepath: Path) -> Dict:
        """JSON dosyasını yükle"""
        try:
            # Dosya var mı kontrol et
            if not filepath.exists():
                logger.error(f"❌ Dosya bulunamadı: {filepath}")
                return None

            with open(filepath, 'r', encoding='utf-8') as f:
                data = json.load(f)

            logger.info(f"✅ {filepath} yüklendi")
            return data
        except Exception as e:
            logger.error(f"❌ {filepath} yükleme hatası: {e}")
            return None

    def transform_game(self, game: Dict) -> Dict:
        """Game verisini Supabase formatına çevir"""
        return {
            'game_id': game['game_id'],
            'game_date': game['game_date'],
            'season': game['season'],
            'season_type': game['season_type'],
            'away_team_id': game['away_team_id'],
            'away_team_name': game['away_team_name'],
            'away_team_code': game['away_team_code'],
            'away_score': game.get('away_score'),
            'home_team_id': game['home_team_id'],
            'home_team_name': game['home_team_name'],
            'home_team_code': game['home_team_code'],
            'home_score': game.get('home_score'),
            'game_status': game['game_status'],
            'game_status_code': game['game_status_code'],
            'game_url': game.get('game_url'),
            'box_score_url': game.get('box_score_url'),
            'scraped_at': game.get('scraped_at'),
            'updated_at': datetime.now().isoformat()
        }

    def transform_log(self, log: Dict) -> Dict:
        """Player log verisini Supabase formatına çevir"""
        return {
            'game_id': log['game_id'],
            'player_id': log['player_id'],
            'game_date': log['game_date'],
            'season': log['season'],
            'season_type': log['season_type'],
            'player_name': log['player_name'],
            'home_away': log['home_away'],
            'player_team_name': log['player_team_name'],
            'player_team_code': log['player_team_code'],
            'opponent_team_name': log['opponent_team_name'],
            'opponent_team_code': log['opponent_team_code'],
            'is_played': str(log.get('is_played', '')),
            'min': log.get('MIN'),
            'fgm': log.get('FGM'),
            'fga': log.get('FGA'),
            'fg_pct': log.get('FG%'),
            'three_pm': log.get('3PM'),
            'three_pa': log.get('3PA'),
            'three_pct': log.get('3P%'),
            'ftm': log.get('FTM'),
            'fta': log.get('FTA'),
            'ft_pct': log.get('FT%'),
            'oreb': log.get('OREB'),
            'dreb': log.get('DREB'),
            'reb': log.get('REB'),
            'ast': log.get('AST'),
            'stl': log.get('STL'),
            'blk': log.get('BLK'),
            'to_turnovers': log.get('TO'),
            'pf': log.get('PF'),
            'pts': log.get('PTS'),
            'plus_minus': log.get('+/-'),
            'scraped_at': log.get('scraped_at'),
            'updated_at': datetime.now().isoformat()
        }

    def get_existing_game_ids(self) -> set:
        """Supabase'deki mevcut game_id'leri çek"""
        try:
            response = self.supabase.table(Config.TABLE_GAMES).select('game_id').execute()
            return {row['game_id'] for row in response.data}
        except Exception as e:
            logger.warning(f"⚠️ Mevcut game_id'ler alınamadı: {e}")
            return set()

    def get_existing_log_keys(self) -> set:
        """Supabase'deki mevcut (game_id, player_id) kombinasyonlarını çek"""
        try:
            response = self.supabase.table(Config.TABLE_PLAYER_LOGS).select('game_id,player_id').execute()
            return {(row['game_id'], row['player_id']) for row in response.data}
        except Exception as e:
            logger.warning(f"⚠️ Mevcut log key'ler alınamadı: {e}")
            return set()

    def filter_new_records(self, records: List[Dict], existing_keys: set, key_fields: List[str]) -> Tuple[
        List[Dict], int]:
        """Yeni kayıtları filtrele"""
        new_records = []
        skipped = 0

        for record in records:
            if len(key_fields) == 1:
                key = record[key_fields[0]]
            else:
                key = tuple(record[field] for field in key_fields)

            if key not in existing_keys:
                new_records.append(record)
            else:
                skipped += 1

        return new_records, skipped

    def upload_games_to_supabase(self, games: List[Dict]) -> bool:
        """Games'i Supabase'e yükle"""
        if not games:
            logger.warning("⚠️ Yüklenecek game bulunamadı")
            return True

        logger.info(f"\n{'=' * 80}")
        logger.info(f"📤 {len(games)} game '{Config.TABLE_GAMES}' tablosuna yükleniyor...")
        logger.info(f"📋 Upload Mode: {Config.STATS_UPLOAD_MODE.upper()}")
        logger.info(f"{'=' * 80}\n")

        try:
            transformed_games = [self.transform_game(g) for g in games]

            if Config.STATS_UPLOAD_MODE == "skip":
                logger.info("🔍 Mevcut game_id'ler kontrol ediliyor...")
                existing_ids = self.get_existing_game_ids()
                logger.info(f"   📊 Veritabanında {len(existing_ids)} game bulundu")

                new_games, skipped = self.filter_new_records(
                    transformed_games,
                    existing_ids,
                    ['game_id']
                )

                logger.info(f"   🆕 {len(new_games)} yeni game")
                logger.info(f"   ⏭️  {skipped} game zaten mevcut (skip edildi)")

                if not new_games:
                    logger.info("✅ Tüm games zaten mevcut")
                    return True

                total_uploaded = 0
                for i in range(0, len(new_games), Config.UPLOAD_BATCH_SIZE):
                    batch = new_games[i:i + Config.UPLOAD_BATCH_SIZE]
                    response = self.supabase.table(Config.TABLE_GAMES).insert(batch).execute()
                    total_uploaded += len(batch)
                    logger.info(f"  ✅ {total_uploaded}/{len(new_games)} yeni game yüklendi")

            elif Config.STATS_UPLOAD_MODE == "upsert":
                total_uploaded = 0
                for i in range(0, len(transformed_games), Config.UPLOAD_BATCH_SIZE):
                    batch = transformed_games[i:i + Config.UPLOAD_BATCH_SIZE]
                    response = self.supabase.table(Config.TABLE_GAMES).upsert(
                        batch,
                        on_conflict='game_id'
                    ).execute()
                    total_uploaded += len(batch)
                    logger.info(f"  ✅ {total_uploaded}/{len(transformed_games)} game upsert edildi")

            elif Config.STATS_UPLOAD_MODE == "replace":
                game_ids = [g['game_id'] for g in transformed_games]
                logger.info("🗑️  Mevcut kayıtlar siliniyor...")
                for game_id in game_ids:
                    self.supabase.table(Config.TABLE_GAMES).delete().eq('game_id', game_id).execute()
                logger.info("✅ Mevcut kayıtlar silindi")

                total_uploaded = 0
                for i in range(0, len(transformed_games), Config.UPLOAD_BATCH_SIZE):
                    batch = transformed_games[i:i + Config.UPLOAD_BATCH_SIZE]
                    response = self.supabase.table(Config.TABLE_GAMES).insert(batch).execute()
                    total_uploaded += len(batch)
                    logger.info(f"  ✅ {total_uploaded}/{len(transformed_games)} game yüklendi")

            else:
                logger.error(f"❌ Geçersiz UPLOAD_MODE: {Config.STATS_UPLOAD_MODE}")
                return False

            logger.info(f"\n✅ Games başarıyla yüklendi!")
            return True

        except Exception as e:
            logger.error(f"❌ Games upload hatası: {e}")
            import traceback
            traceback.print_exc()
            return False

    def upload_logs_to_supabase(self, logs: List[Dict]) -> bool:
        """Player logs'u Supabase'e yükle"""
        if not logs:
            logger.warning("⚠️ Yüklenecek log bulunamadı")
            return True

        logger.info(f"\n{'=' * 80}")
        logger.info(f"📤 {len(logs)} player log '{Config.TABLE_PLAYER_LOGS}' tablosuna yükleniyor...")
        logger.info(f"📋 Upload Mode: {Config.STATS_UPLOAD_MODE.upper()}")
        logger.info(f"{'=' * 80}\n")

        try:
            transformed_logs = [self.transform_log(log) for log in logs]

            if Config.STATS_UPLOAD_MODE == "skip":
                logger.info("🔍 Mevcut log key'ler kontrol ediliyor...")
                existing_keys = self.get_existing_log_keys()
                logger.info(f"   📊 Veritabanında {len(existing_keys)} log bulundu")

                new_logs, skipped = self.filter_new_records(
                    transformed_logs,
                    existing_keys,
                    ['game_id', 'player_id']
                )

                logger.info(f"   🆕 {len(new_logs)} yeni log")
                logger.info(f"   ⏭️  {skipped} log zaten mevcut (skip edildi)")

                if not new_logs:
                    logger.info("✅ Tüm logs zaten mevcut")
                    return True

                total_uploaded = 0
                for i in range(0, len(new_logs), Config.UPLOAD_BATCH_SIZE):
                    batch = new_logs[i:i + Config.UPLOAD_BATCH_SIZE]
                    response = self.supabase.table(Config.TABLE_PLAYER_LOGS).insert(batch).execute()
                    total_uploaded += len(batch)
                    logger.info(f"  ✅ {total_uploaded}/{len(new_logs)} yeni log yüklendi")

            elif Config.STATS_UPLOAD_MODE == "upsert":
                total_uploaded = 0
                for i in range(0, len(transformed_logs), Config.UPLOAD_BATCH_SIZE):
                    batch = transformed_logs[i:i + Config.UPLOAD_BATCH_SIZE]
                    response = self.supabase.table(Config.TABLE_PLAYER_LOGS).upsert(
                        batch,
                        on_conflict='game_id,player_id'
                    ).execute()
                    total_uploaded += len(batch)
                    logger.info(f"  ✅ {total_uploaded}/{len(transformed_logs)} log upsert edildi")

            elif Config.STATS_UPLOAD_MODE == "replace":
                log_keys = [(log['game_id'], log['player_id']) for log in transformed_logs]
                logger.info("🗑️  Mevcut kayıtlar siliniyor...")
                for game_id, player_id in log_keys:
                    self.supabase.table(Config.TABLE_PLAYER_LOGS).delete().match({
                        'game_id': game_id,
                        'player_id': player_id
                    }).execute()
                logger.info("✅ Mevcut kayıtlar silindi")

                total_uploaded = 0
                for i in range(0, len(transformed_logs), Config.UPLOAD_BATCH_SIZE):
                    batch = transformed_logs[i:i + Config.UPLOAD_BATCH_SIZE]
                    response = self.supabase.table(Config.TABLE_PLAYER_LOGS).insert(batch).execute()
                    total_uploaded += len(batch)
                    logger.info(f"  ✅ {total_uploaded}/{len(transformed_logs)} log yüklendi")

            else:
                logger.error(f"❌ Geçersiz UPLOAD_MODE: {Config.STATS_UPLOAD_MODE}")
                return False

            logger.info(f"\n✅ Logs başarıyla yüklendi!")
            return True

        except Exception as e:
            logger.error(f"❌ Logs upload hatası: {e}")
            import traceback
            traceback.print_exc()
            return False

    def run(self):
        """Ana pipeline'ı çalıştır"""
        logger.info("\n" + "=" * 80)
        logger.info("🏀 NBA DATA PIPELINE BAŞLIYOR")
        logger.info("=" * 80 + "\n")

        start_time = datetime.now()

        if Config.RUN_GAMES_SCRAPER:
            success = self.run_scraper(
                Config.DIR_PLAYER_STATS / 'nba_games_scraper.py',
                "NBA Games Scraper"
            )
            if not success:
                logger.error("❌ Games scraper başarısız")
                return

        if Config.RUN_LOGS_SCRAPER:
            success = self.run_scraper(
                Config.DIR_PLAYER_STATS / 'player_games_scraper.py',
                "Player Game Logs Scraper"
            )
            if not success:
                logger.error("❌ Logs scraper başarısız")
                return

        if Config.UPLOAD_TO_SUPABASE:
            games_data = self.load_json(Config.FILE_GAMES_JSON)
            if games_data:
                games = games_data.get('games', [])
                self.upload_games_to_supabase(games)

            logs_data = self.load_json(Config.FILE_PLAYER_LOGS_JSON)
            if logs_data:
                logs = logs_data.get('logs', [])
                self.upload_logs_to_supabase(logs)

        end_time = datetime.now()
        duration = (end_time - start_time).total_seconds()

        logger.info("\n" + "=" * 80)
        logger.info("✅ NBA DATA PIPELINE TAMAMLANDI!")
        logger.info(f"⏱️  Süre: {duration:.2f} saniye")
        logger.info("=" * 80 + "\n")


# ============================================================================
# 🎯 MAIN
# ============================================================================
if __name__ == "__main__":
    pipeline = NbaPipeline()
    pipeline.run()