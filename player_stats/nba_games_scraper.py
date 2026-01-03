# nba_games_scraper.py
import json
import time
from datetime import datetime, timedelta
from pathlib import Path
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.chrome.options import Options
import logging

import sys
from pathlib import Path

# Add root directory to sys.path to import config
sys.path.append(str(Path(__file__).resolve().parent.parent))

from config import Config

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


# ============================================================================
# 🏀 NBA GAMES SCRAPER
# ============================================================================
class NBAGamesScraper:
    def __init__(self):
        """
        NBA Games Scraper - Team game logs (maç sonuçları)
        """


        # Chrome options
        chrome_options = Options()
        if Config.HEADLESS_MODE:
            chrome_options.add_argument('--headless')
        chrome_options.add_argument('--disable-gpu')
        chrome_options.add_argument('--no-sandbox')
        chrome_options.add_argument('--disable-dev-shm-usage')
        chrome_options.add_argument('--window-size=1920,1080')
        chrome_options.add_argument('user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36')

        self.driver = webdriver.Chrome(options=chrome_options)
        self.wait = WebDriverWait(self.driver, 15)

        # Mevcut verileri yükle
        self.existing_games = self.load_existing_games()

        logger.info(f"📊 Mevcut kayıtlı maç sayısı: {len(self.existing_games)}")

    def load_existing_games(self) -> dict:
        """
        Mevcut JSON dosyasını yükle

        Returns:
            dict: game_id -> game_data mapping
        """
        output_file = Path(Config.FILE_GAMES_JSON)

        if not output_file.exists():
            logger.info(f"📝 '{Config.FILE_GAMES_JSON}' bulunamadı, yeni dosya oluşturulacak")
            return {}

        try:
            with open(output_file, 'r', encoding='utf-8') as f:
                data = json.load(f)

            # List ise dict'e çevir (game_id -> game mapping)
            if isinstance(data, list):
                games_dict = {game['game_id']: game for game in data}
            elif isinstance(data, dict) and 'games' in data:
                games_dict = {game['game_id']: game for game in data['games']}
            else:
                games_dict = data

            logger.info(f"✅ {len(games_dict)} mevcut maç yüklendi")
            return games_dict

        except Exception as e:
            logger.error(f"❌ JSON yükleme hatası: {e}")
            return {}

    def get_last_finished_game_date(self) -> datetime:
        """
        Son biten maçın (game_status_code=3) tarihini bul

        Returns:
            datetime: Son biten maçın tarihi veya START_DATE
        """
        if not self.existing_games:
            start_date = datetime.strptime(Config.GAMES_START_DATE, '%Y-%m-%d')
            logger.info(f"📅 Mevcut veri yok, START_DATE kullanılıyor: {Config.GAMES_START_DATE}")
            return start_date

        # Biten maçları filtrele (game_status_code = 3)
        finished_games = [
            game for game in self.existing_games.values()
            if game.get('game_status_code') == '3' or game.get('game_status_code') == 3
        ]

        if not finished_games:
            start_date = datetime.strptime(Config.GAMES_START_DATE, '%Y-%m-%d')
            logger.info(f"📅 Biten maç yok, START_DATE kullanılıyor: {Config.GAMES_START_DATE}")
            return start_date

        # En son tarihi bul
        last_date_str = max(game['game_date'] for game in finished_games)
        last_date = datetime.strptime(last_date_str, '%Y-%m-%d')

        logger.info(f"📅 Son biten maç tarihi: {last_date_str}")
        return last_date

    def determine_date_range(self) -> tuple:
        """
        Scraping için tarih aralığını belirle

        Returns:
            tuple: (start_date, end_date)
        """
        end_date = datetime.now() + timedelta(days=Config.GAMES_DAYS_FORWARD)

        if Config.GAMES_INCREMENTAL_MODE:
            # Incremental mode: Son biten maçtan devam et
            start_date = self.get_last_finished_game_date()
            logger.info(f"🔄 Incremental Mode: Son tarihten başlanıyor")
        else:
            # Full scrape mode: Baştan başla
            start_date = datetime.strptime(Config.GAMES_START_DATE, '%Y-%m-%d')
            logger.info(f"🔄 Full Scrape Mode: Başlangıç tarihinden başlanıyor")

        logger.info(f"📅 Tarih aralığı: {start_date.strftime('%Y-%m-%d')} → {end_date.strftime('%Y-%m-%d')}")
        return start_date, end_date

    def parse_game_id_info(self, game_id: str) -> dict:
        """
        Game ID'den bilgileri çıkar

        Args:
            game_id (str): Örn: '0022500001'

        Returns:
            dict: season_type ve season bilgileri
        """
        season_type_code = game_id[2]
        season_code = game_id[3:5]

        season_type_map = {
            '2': 'Regular Season',
            '4': 'Playoffs',
            '5': 'Play-In Tournament',
            '3': 'In-Season Tournament'
        }

        season_type = season_type_map.get(season_type_code, 'Unknown')
        season = f"20{season_code}-{int(season_code) + 1}"

        return {
            'season_type': season_type,
            'season': season
        }

    def scrape_games_for_date(self, date: datetime) -> list:
        """
        Belirli bir tarihteki tüm maçları çek

        Args:
            date (datetime): Tarih

        Returns:
            list: Maç bilgileri
        """
        date_str = date.strftime('%Y-%m-%d')
        url = f"https://www.nba.com/games?date={date_str}"

        logger.info(f"🔍 {date_str} tarihi kontrol ediliyor...")

        try:
            self.driver.get(url)
            time.sleep(Config.GAMES_PAGE_LOAD_WAIT)

            # Scroll yap
            self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
            time.sleep(Config.GAMES_SCROLL_WAIT)

            # Maç kartlarını bul
            game_cards = self.driver.find_elements(By.CSS_SELECTOR, 'a.GameCard_gcm__SKtfh')

            if len(game_cards) == 0:
                game_cards = self.driver.find_elements(By.CSS_SELECTOR, 'a[href*="/game/"]')

            logger.info(f"  📋 {len(game_cards)} kart bulundu")

            games = []

            for idx, card in enumerate(game_cards, 1):
                try:
                    href = card.get_attribute('href')

                    if '/game/' in href:
                        game_id = href.split('/')[-1].split('-')[-1]

                        parts = href.split('/')[-1].split('-')
                        away_team_code = parts[0].upper() if len(parts) > 0 else None
                        home_team_code = parts[2].upper() if len(parts) > 2 else None

                        team_elements = card.find_elements(
                            By.CSS_SELECTOR,
                            'div.MatchupCardTeamName_base__PBkuX'
                        )

                        if len(team_elements) >= 2:
                            away_team_id = team_elements[0].get_attribute('data-team-id')
                            away_team_name = team_elements[0].find_element(
                                By.CSS_SELECTOR,
                                'span.MatchupCardTeamName_teamName__9YaBA'
                            ).text

                            home_team_id = team_elements[1].get_attribute('data-team-id')
                            home_team_name = team_elements[1].find_element(
                                By.CSS_SELECTOR,
                                'span.MatchupCardTeamName_teamName__9YaBA'
                            ).text

                            away_score = None
                            home_score = None
                            game_status = None
                            game_status_code = None

                            try:
                                status_container = card.find_element(
                                    By.CSS_SELECTOR,
                                    'div.GameCardMatchupStatusText_gcs__2yfjE'
                                )

                                game_status_code = status_container.get_attribute('data-game-status')

                                status_element = status_container.find_element(
                                    By.CSS_SELECTOR,
                                    'p.GameCardMatchupStatusText_gcsText__PcQUX'
                                )
                                game_status_text = status_element.text

                                if game_status_code == '1':
                                    game_status = 'Scheduled'

                                elif game_status_code == '2':
                                    game_status = f'Live - {game_status_text}'

                                    try:
                                        score_elements = card.find_elements(
                                            By.CSS_SELECTOR,
                                            'p.MatchupCardScore_p__dfNvc'
                                        )
                                        if len(score_elements) >= 2:
                                            away_score = int(score_elements[0].text)
                                            home_score = int(score_elements[1].text)
                                    except:
                                        pass

                                elif game_status_code == '3':
                                    game_status = game_status_text

                                    try:
                                        score_elements = card.find_elements(
                                            By.CSS_SELECTOR,
                                            'p.MatchupCardScore_p__dfNvc'
                                        )
                                        if len(score_elements) >= 2:
                                            away_score = int(score_elements[0].text)
                                            home_score = int(score_elements[1].text)
                                    except:
                                        pass
                                else:
                                    game_status = game_status_text

                            except Exception as e:
                                logger.warning(f"    ⚠️ Status bilgisi alınamadı: {e}")
                                game_status = 'Unknown'

                            game_info = self.parse_game_id_info(game_id)
                            box_score_url = f"https://www.nba.com/game/{away_team_code.lower()}-vs-{home_team_code.lower()}-{game_id}/box-score"

                            game_data = {
                                'game_date': date_str,
                                'game_id': game_id,
                                'season_type': game_info['season_type'],
                                'season': game_info['season'],
                                'away_team_id': away_team_id,
                                'away_team_name': away_team_name,
                                'away_team_code': away_team_code,
                                'away_score': away_score,
                                'home_team_id': home_team_id,
                                'home_team_name': home_team_name,
                                'home_team_code': home_team_code,
                                'home_score': home_score,
                                'game_status': game_status,
                                'game_status_code': game_status_code,
                                'game_url': f"https://www.nba.com{href}",
                                'box_score_url': box_score_url,
                                'scraped_at': datetime.now().isoformat()
                            }

                            games.append(game_data)

                            status_icon = "🟢" if game_status_code == '3' else "🟡" if game_status_code == '2' else "⚪"
                            logger.info(f"    {status_icon} {away_team_name} @ {home_team_name} - {game_status}")

                except Exception as e:
                    logger.warning(f"    ⚠️ Kart {idx} işlenirken hata: {e}")
                    continue

            logger.info(f"✅ {date_str}: {len(games)} maç bulundu")
            return games

        except Exception as e:
            logger.error(f"❌ {date_str} hatası: {e}")
            return []

    def merge_and_save_games(self, new_games: list):
        """
        Yeni maçları mevcut verilerle birleştir ve kaydet

        Args:
            new_games (list): Yeni çekilen maçlar
        """
        # Yeni maçları ekle/güncelle (game_id bazlı)
        updated_count = 0
        new_count = 0

        for game in new_games:
            game_id = game['game_id']

            if game_id in self.existing_games:
                # Mevcut maç - güncelle
                old_status = self.existing_games[game_id].get('game_status_code')
                new_status = game.get('game_status_code')

                self.existing_games[game_id] = game

                if old_status != new_status:
                    logger.info(f"  🔄 {game_id} güncellendi: {old_status} → {new_status}")
                    updated_count += 1
            else:
                # Yeni maç - ekle
                self.existing_games[game_id] = game
                new_count += 1

        # JSON formatına çevir ve kaydet
        games_list = list(self.existing_games.values())

        # Tarihe göre sırala (en yeni en üstte)
        games_list.sort(key=lambda x: x['game_date'], reverse=True)

        output_data = {
            'metadata': {
                'total_games': len(games_list),
                'last_updated': datetime.now().isoformat(),
                'date_range': {
                    'earliest': min(g['game_date'] for g in games_list),
                    'latest': max(g['game_date'] for g in games_list)
                }
            },
            'games': games_list
        }

        # Kaydet
        with open(Config.FILE_GAMES_JSON, 'w', encoding='utf-8') as f:
            json.dump(output_data, f, indent=2, ensure_ascii=False)

        logger.info(f"💾 {Config.FILE_GAMES_JSON} kaydedildi")
        logger.info(f"📊 Toplam: {len(games_list)} maç | Yeni: {new_count} | Güncellenen: {updated_count}")

    def run(self):
        """Ana scraping döngüsü"""
        logger.info("🚀 NBA Games Scraper başlıyor...")
        logger.info(f"⚙️  Mode: {'Incremental' if Config.GAMES_INCREMENTAL_MODE else 'Full Scrape'}")

        # Tarih aralığını belirle
        start_date, end_date = self.determine_date_range()

        all_new_games = []
        current_date = start_date

        # Tarih döngüsü
        while current_date <= end_date:
            games = self.scrape_games_for_date(current_date)
            all_new_games.extend(games)

            current_date += timedelta(days=1)
            time.sleep(Config.GAMES_RATE_LIMIT_SLEEP)

        logger.info(f"📊 Bu session'da {len(all_new_games)} maç çekildi")

        # Merge ve kaydet
        if all_new_games:
            self.merge_and_save_games(all_new_games)
        else:
            logger.warning("⚠️ Yeni maç bulunamadı!")

        return self.existing_games

    def close(self):
        """Driver'ı kapat"""
        self.driver.quit()
        logger.info("🔚 Scraper kapatıldı")


# ============================================================================
# 🎯 MAIN
# ============================================================================
if __name__ == "__main__":
    scraper = NBAGamesScraper()

    try:
        games = scraper.run()
        print(f"\n✅ Toplam {len(games)} maç kaydedildi")
    finally:
        scraper.close()