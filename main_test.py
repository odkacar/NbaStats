# main.py
"""
NBA Stats & Betting Data - Master Pipeline
===========================================

Bu ana pipeline 3 bağımsız pipeline'ı sırasıyla çalıştırır:

1. Player Stats Pipeline (player_stats/stats_main.py)
   - NBA Games Scraper → player_stats/nba_games.json
   - Player Game Logs Scraper → player_stats/nba_player_game_logs.json
   - Supabase Upload

2. Betting Data Pipeline (betting_data/main_props.py)
   - Odds Scraper (FanDuel) → betting_data/nba_player_props_fanduel.csv
   - Betting Processor → betting_data/nba_player_props.json
   - Supabase Upload

3. Team Profile Data Pipeline (team_profile_data/team_profile_main.py)
   - Team Profile Scraper → team_profile_data/nba_team_profiles.json
   - Team Opponent Profile Scraper → team_profile_data/nba_team_opp_profiles.json
   - Supabase Upload

Her pipeline kendi klasöründeki dosyalarla çalışır.
"""

import sys
import subprocess
import logging
from pathlib import Path
from datetime import datetime

# Logging setup
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s: %(message)s'
)
logger = logging.getLogger(__name__)


class MasterPipeline:
    """Tüm pipeline'ları yöneten ana sınıf"""

    def __init__(self):
        self.base_dir = Path(__file__).parent

        # Pipeline script path'leri
        self.stats_main = self.base_dir / 'player_stats' / 'stats_main.py'
        self.betting_main = self.base_dir / 'betting_data' / 'main_props.py'
        self.team_profile_main = self.base_dir / 'team_profile_data' / 'team_profile_main.py'

        # Her pipeline'ın working directory'si kendi klasörü olmalı
        self.stats_dir = self.base_dir / 'player_stats'
        self.betting_dir = self.base_dir / 'betting_data'
        self.team_profile_dir = self.base_dir / 'team_profile_data'

    def run_script(self, script_path: Path, script_name: str, working_dir: Path) -> bool:
        """
        Python script'ini subprocess ile çalıştır

        Args:
            script_path: Script'in tam yolu
            script_name: Script'in açıklayıcı ismi (log için)
            working_dir: Script'in çalışacağı dizin (ÖNEMLİ!)

        Returns:
            bool: Başarılı ise True
        """
        logger.info("\n" + "=" * 80)
        logger.info(f"🚀 {script_name} BAŞLIYOR")
        logger.info(f"📁 Script: {script_path}")
        logger.info(f"📂 Working Dir: {working_dir}")
        logger.info("=" * 80 + "\n")

        if not script_path.exists():
            logger.error(f"❌ Script bulunamadı: {script_path}")
            return False

        try:
            # Script'i kendi klasöründe çalıştır (cwd parametresi önemli!)
            process = subprocess.Popen(
                [sys.executable, str(script_path)],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                universal_newlines=True,
                cwd=str(working_dir)  # ⬅️ BU SATIRLAR ÖNEMLİ!
            )

            # Output'u satır satır oku ve göster
            for line in process.stdout:
                print(line, end='')

            # Process'in bitmesini bekle
            return_code = process.wait()

            if return_code == 0:
                logger.info(f"\n✅ {script_name} başarıyla tamamlandı!")
                return True
            else:
                logger.error(f"\n❌ {script_name} hata ile sonlandı (exit code: {return_code})")
                return False

        except Exception as e:
            logger.error(f"❌ {script_name} çalıştırma hatası: {e}")
            import traceback
            traceback.print_exc()
            return False

    def run(self):
        """Ana pipeline'ı çalıştır"""
        print("\n" + "=" * 80)
        print("🎯 NBA MASTER PIPELINE")
        print("=" * 80)
        print(f"⏰ Başlangıç: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print("\n📋 Çalışacak Pipeline'lar:")
        print("   1️⃣  Player Stats Pipeline (player_stats klasöründe)")
        print("   2️⃣  Betting Data Pipeline (betting_data klasöründe)")
        print("   3️⃣  Team Profile Data Pipeline (team_profile_data klasöründe)")
        print("=" * 80 + "\n")

        start_time = datetime.now()

        # ====================================================================
        # PIPELINE 1: PLAYER STATS
        # ====================================================================
        success_stats = self.run_script(
            self.stats_main,
            "PLAYER STATS PIPELINE",
            self.stats_dir  # ⬅️ player_stats klasöründe çalışsın
        )

        if not success_stats:
            logger.error("❌ Player Stats Pipeline başarısız! Pipeline durduruluyor.")
            return False

        # ====================================================================
        # PIPELINE 2: BETTING DATA
        # ====================================================================
        success_betting = self.run_script(
            self.betting_main,
            "BETTING DATA PIPELINE",
            self.betting_dir  # ⬅️ betting_data klasöründe çalışsın
        )

        if not success_betting:
            logger.error("❌ Betting Data Pipeline başarısız! Pipeline durduruluyor.")
            return False

        # ====================================================================
        # PIPELINE 3: TEAM PROFILE DATA
        # ====================================================================
        success_team_profile = self.run_script(
            self.team_profile_main,
            "TEAM PROFILE DATA PIPELINE",
            self.team_profile_dir  # ⬅️ team_profile_data klasöründe çalışsın
        )

        if not success_team_profile:
            logger.error("❌ Team Profile Data Pipeline başarısız!")
            return False

        # ====================================================================
        # ÖZET
        # ====================================================================
        elapsed = (datetime.now() - start_time).total_seconds()

        print("\n" + "=" * 80)
        print("✅ TÜM PIPELINE'LAR BAŞARIYLA TAMAMLANDI!")
        print("=" * 80)
        print(f"\n📊 Özet:")
        print(f"   ✅ Player Stats Pipeline: Başarılı")
        print(f"   ✅ Betting Data Pipeline: Başarılı")
        print(f"   ✅ Team Profile Data Pipeline: Başarılı")
        print(f"\n⏱️  Toplam Süre: {elapsed:.1f} saniye ({elapsed / 60:.1f} dakika)")
        print("=" * 80 + "\n")

        return True


def main():
    """Ana fonksiyon"""
    pipeline = MasterPipeline()
    success = pipeline.run()

    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()