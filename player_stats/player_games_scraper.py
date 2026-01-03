# nba_player_game_logs_scraper.py
import json
import time
import random
from pathlib import Path
from datetime import datetime, timedelta
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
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
# 🏀 PLAYER GAME LOGS SCRAPER
# ============================================================================
class PlayerGameLogsScraper:
    def __init__(self):
        """
        NBA Player Game Logs Scraper
        """

        self.driver = None
        self.wait = None

        # Browser'ı başlat
        self._init_browser()

        # Mevcut logları ve maçları yükle
        self.existing_logs = self.load_existing_logs()
        self.games = self.load_games()

        logger.info(f"📊 Mevcut kayıtlı log sayısı: {len(self.existing_logs)}")
        logger.info(f"🏀 Toplam maç sayısı: {len(self.games)}")

    def _init_browser(self):
        """Browser'ı başlat veya restart et"""
        if self.driver:
            try:
                self.driver.quit()
            except:
                pass

        # Chrome setup
        chrome_options = Options()
        if Config.HEADLESS_MODE:
            chrome_options.add_argument('--headless')
        chrome_options.add_argument('--disable-gpu')
        chrome_options.add_argument('--no-sandbox')
        chrome_options.add_argument('--disable-dev-shm-usage')  # Memory problemi için
        chrome_options.add_argument('--window-size=1920,1080')
        chrome_options.add_argument('--disable-blink-features=AutomationControlled')
        chrome_options.add_argument(
            'user-agent=Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36')
        chrome_options.page_load_strategy = 'eager'

        self.driver = webdriver.Chrome(options=chrome_options)
        self.wait = WebDriverWait(self.driver, Config.LOGS_PAGE_LOAD_WAIT)

        logger.info("🌐 Browser başlatıldı")

    def load_existing_logs(self) -> dict:
        """
        Mevcut player game logs'u yükle

        Returns:
            dict: (game_id, player_id) -> log_data mapping
        """
        output_file = Path(Config.FILE_PLAYER_LOGS_JSON)

        if not output_file.exists():
            logger.info(f"📝 '{Config.FILE_PLAYER_LOGS_JSON}' bulunamadı, yeni dosya oluşturulacak")
            return {}

        try:
            with open(output_file, 'r', encoding='utf-8') as f:
                data = json.load(f)

            # List ise dict'e çevir
            if isinstance(data, list):
                logs_dict = {f"{log['game_id']}_{log['player_id']}": log for log in data}
            elif isinstance(data, dict) and 'logs' in data:
                logs_dict = {f"{log['game_id']}_{log['player_id']}": log for log in data['logs']}
            else:
                logs_dict = data

            logger.info(f"✅ {len(logs_dict)} mevcut log yüklendi")
            return logs_dict

        except Exception as e:
            logger.error(f"❌ JSON yükleme hatası: {e}")
            return {}

    def load_games(self) -> list:
        """
        nba_games.json'dan maçları yükle

        Returns:
            list: Maç bilgileri
        """
        games_file = Path(Config.FILE_GAMES_JSON)

        if not games_file.exists():
            logger.error(f"❌ '{Config.FILE_GAMES_JSON}' bulunamadı!")
            return []

        try:
            with open(games_file, 'r', encoding='utf-8') as f:
                data = json.load(f)

            # games listesini al
            if isinstance(data, dict) and 'games' in data:
                games = data['games']
            elif isinstance(data, list):
                games = data
            else:
                games = []

            logger.info(f"✅ {len(games)} maç yüklendi")
            return games

        except Exception as e:
            logger.error(f"❌ Maç yükleme hatası: {e}")
            return []

    def get_games_to_scrape(self) -> list:
        """
        Çekilecek maçları belirle

        Returns:
            list: Çekilecek maçlar
        """
        # Sadece biten maçları filtrele (game_status_code = 3)
        if Config.LOGS_ONLY_FINISHED_GAMES:
            finished_games = [
                game for game in self.games
                if str(game.get('game_status_code')) == '3'
            ]
        else:
            finished_games = self.games

        logger.info(f"📊 Biten maç sayısı: {len(finished_games)}")

        # MODE 0: Full Scrape - Tüm maçları çek
        if Config.LOGS_MODE == 0:
            logger.info(f"🔄 MODE 0: Full Scrape - {len(finished_games)} maç çekilecek")
            return finished_games

        # MODE 1 ve 2 için mevcut game_id'leri bul
        existing_game_ids = set()
        for key in self.existing_logs.keys():
            game_id = key.split('_')[0]
            existing_game_ids.add(game_id)

        # Yeni maçları bul (hiç çekilmemiş)
        new_games = [
            game for game in finished_games
            if game['game_id'] not in existing_game_ids
        ]

        # MODE 1: Incremental - Sadece yeni maçları çek
        if Config.LOGS_MODE == 1:
            logger.info(f"🔄 MODE 1: Incremental")
            logger.info(f"   🆕 Yeni maçlar: {len(new_games)}")
            return new_games

        # MODE 2: Incremental + Update Recent - Yeni maçlar + son N günü güncelle
        if Config.LOGS_MODE == 2:
            today = datetime.now().date()
            cutoff_date = today - timedelta(days=Config.LOGS_RECHECK_LAST_N_DAYS)
            cutoff_date_str = cutoff_date.strftime('%Y-%m-%d')

            # Son N günün maçlarını bul (yeni olsun olmasın)
            recent_games = [
                game for game in finished_games
                if game.get('game_date', '') >= cutoff_date_str
            ]

            # Her iki listeyi birleştir (duplicate'leri kaldır)
            games_to_scrape_dict = {}

            for game in new_games:
                games_to_scrape_dict[game['game_id']] = game

            for game in recent_games:
                games_to_scrape_dict[game['game_id']] = game

            games_to_scrape = list(games_to_scrape_dict.values())

            # İstatistikler
            recent_update_count = len([g for g in recent_games if g['game_id'] in existing_game_ids])

            logger.info(f"🔄 MODE 2: Incremental + Update Recent")
            logger.info(f"   📅 Cutoff date: {cutoff_date_str}")
            logger.info(f"   🆕 Yeni maçlar: {len(new_games)}")
            logger.info(f"   🔄 Son {Config.LOGS_RECHECK_LAST_N_DAYS} gün (update): {recent_update_count}")
            logger.info(f"   📊 Toplam: {len(games_to_scrape)} maç çekilecek")

            return games_to_scrape

        # Geçersiz MODE
        logger.error(f"❌ Geçersiz MODE: {Config.LOGS_MODE}. MODE 0, 1, veya 2 olmalı!")
        return []

    def scrape_box_score(self, game: dict, retry_count: int = 0) -> list:
        """
        Tek bir maçın box score'unu çek

        Args:
            game (dict): Maç bilgisi
            retry_count (int): Retry sayısı

        Returns:
            list: Oyuncu logları
        """
        game_id = game['game_id']
        box_score_url = game['box_score_url']

        logger.info(f"🔍 {game_id} - Box score açılıyor...")

        try:
            self.driver.get(box_score_url)

            # Tabloların yüklenmesini bekle
            self.wait.until(EC.presence_of_element_located(
                (By.CSS_SELECTOR, 'section.GameBoxscore_gbTableSection__zTOUg')
            ))

            # URL'den takım kodlarını parse et
            url_parts = box_score_url.split('/game/')[1].split('/')[0]
            game_parts = url_parts.split('-')
            away_team_code = game_parts[0].upper()
            home_team_code = game_parts[2].upper()

            # Game'den away ve home team kodlarını al
            game_away_team = game.get('away_team_code', '').upper()
            game_home_team = game.get('home_team_code', '').upper()

            all_players = []

            # Takım bölümlerini bul
            team_sections = self.driver.find_elements(By.CSS_SELECTOR, 'section.GameBoxscore_gbTableSection__zTOUg')

            # Takım bilgilerini map et
            team_info = []
            for team_idx, section in enumerate(team_sections):
                team_header = section.find_element(By.CSS_SELECTOR, 'h2.GameBoxscoreTeamHeader_gbt__b9B6g')
                team_name = team_header.text.strip()

                if team_idx == 0:
                    team_code = away_team_code
                    opponent_code = home_team_code
                else:
                    team_code = home_team_code
                    opponent_code = away_team_code

                team_info.append({
                    'team_name': team_name,
                    'team_code': team_code,
                    'opponent_code': opponent_code,
                    'section': section
                })

            # Opponent names
            if len(team_info) == 2:
                team_info[0]['opponent_name'] = team_info[1]['team_name']
                team_info[1]['opponent_name'] = team_info[0]['team_name']

            # Her takımı işle
            for info in team_info:
                section = info['section']
                team_name = info['team_name']
                team_code = info['team_code']
                opponent_name = info['opponent_name']
                opponent_code = info['opponent_code']

                try:
                    # Tablo başlıkları
                    thead = section.find_element(By.CSS_SELECTOR, 'thead.StatsTableHead_thead__omZuF')
                    headers = ['player_name']
                    for th in thead.find_elements(By.TAG_NAME, 'th')[1:]:
                        headers.append(th.text.strip())

                    # Tbody
                    tbody = section.find_element(By.CSS_SELECTOR, 'tbody.StatsTableBody_tbody__uvj_P')
                    rows = tbody.find_elements(By.TAG_NAME, 'tr')

                    for row in rows:
                        try:
                            tds = row.find_elements(By.TAG_NAME, 'td')
                            if len(tds) == 0:
                                continue

                            first_td = tds[0]

                            # TOTALS atla
                            if 'TOTALS' in first_td.text:
                                continue

                            # Player bilgileri
                            try:
                                player_link = first_td.find_element(By.CSS_SELECTOR, 'a[href*="/player/"]')
                                player_id = player_link.get_attribute('href').split('/player/')[1].split('/')[0]
                                player_name = player_link.find_element(
                                    By.CSS_SELECTOR,
                                    'span.GameBoxscoreTablePlayer_gbpNameFull__cf_sn'
                                ).text.strip()
                            except:
                                continue

                            # Home/Away belirleme
                            if team_code == game_away_team:
                                home_away = 'A'
                            elif team_code == game_home_team:
                                home_away = 'H'
                            else:
                                home_away = 'A' if team_code == away_team_code else 'H'

                            # Player data
                            player_data = {
                                'game_id': game_id,
                                'game_date': game.get('game_date'),
                                'season': game.get('season'),
                                'season_type': game.get('season_type'),
                                'player_id': player_id,
                                'player_name': player_name,
                                'home_away': home_away,
                                'player_team_name': team_name,
                                'player_team_code': team_code,
                                'opponent_team_name': opponent_name,
                                'opponent_team_code': opponent_code,
                            }

                            # DNP/DND kontrolü
                            if len(tds) == 2:
                                # DNP/DND
                                second_td = tds[1]
                                try:
                                    dnp_span = second_td.find_element(By.CSS_SELECTOR,
                                                                      'span.GameBoxscoreTable_comment__J_Da_')
                                    dnp_reason = dnp_span.text.strip()
                                except:
                                    dnp_reason = second_td.text.strip()

                                player_data['is_played'] = dnp_reason

                                # Tüm statlar None
                                for header in headers[1:]:
                                    player_data[header] = None
                            else:
                                # Normal oyuncu
                                player_data['is_played'] = 1

                                # Statları ekle
                                for i, td in enumerate(tds[1:], 1):
                                    if i < len(headers):
                                        stat_value = td.text.strip()

                                        if stat_value == '' or stat_value == '-':
                                            stat_value = None
                                        elif stat_value.replace('.', '').replace('-', '').replace(':', '').isdigit():
                                            if ':' in stat_value:
                                                pass
                                            elif '.' in stat_value:
                                                stat_value = float(stat_value)
                                            elif stat_value.startswith('-') and len(stat_value) > 1:
                                                stat_value = int(stat_value)
                                            elif stat_value.isdigit():
                                                stat_value = int(stat_value)

                                        player_data[headers[i]] = stat_value

                            # Scraped timestamp
                            player_data['scraped_at'] = datetime.now().isoformat()

                            all_players.append(player_data)

                        except Exception as e:
                            logger.warning(f"  ⚠️ Oyuncu satırı hatası: {e}")
                            continue

                except Exception as e:
                    logger.warning(f"  ⚠️ Takım işleme hatası: {e}")
                    continue

            logger.info(f"✅ {game_id}: {len(all_players)} oyuncu log'u çekildi")
            return all_players

        except Exception as e:
            logger.error(f"❌ {game_id} box score hatası: {e}")

            # Session hatası varsa ve retry hakkı varsa yeniden dene
            if 'invalid session id' in str(e) or 'disconnected' in str(e):
                if retry_count < 2:
                    logger.warning(
                        f"⚠️ Session hatası, browser restart ediliyor ve tekrar deneniyor (retry {retry_count + 1}/2)...")
                    self._init_browser()
                    time.sleep(3)
                    return self.scrape_box_score(game, retry_count + 1)

            return []

    def save_logs(self, new_logs: list):
        """
        Yeni logları mevcut verilerle birleştir ve kaydet

        Args:
            new_logs (list): Yeni çekilen loglar
        """
        updated_count = 0
        new_count = 0

        # Yeni logları ekle/güncelle
        for log in new_logs:
            key = f"{log['game_id']}_{log['player_id']}"

            if key in self.existing_logs:
                updated_count += 1
            else:
                new_count += 1

            self.existing_logs[key] = log

        # List'e çevir
        logs_list = list(self.existing_logs.values())

        # Tarihe göre sırala (en yeni en üstte)
        logs_list.sort(key=lambda x: (x.get('game_date', ''), x.get('player_name', '')), reverse=True)

        # Mode açıklaması
        mode_descriptions = {
            0: "Full Scrape",
            1: "Incremental",
            2: f"Incremental + Update Recent (Last {Config.LOGS_RECHECK_LAST_N_DAYS} days)"
        }

        # JSON formatı
        output_data = {
            'metadata': {
                'total_logs': len(logs_list),
                'total_games': len(set(log['game_id'] for log in logs_list)),
                'total_players': len(set(log['player_id'] for log in logs_list)),
                'last_updated': datetime.now().isoformat(),
                'scraping_mode': Config.LOGS_MODE,
                'scraping_mode_description': mode_descriptions.get(Config.LOGS_MODE, 'Unknown'),
                'recheck_last_n_days': Config.LOGS_RECHECK_LAST_N_DAYS if Config.LOGS_MODE == 2 else None
            },
            'logs': logs_list
        }

        # Kaydet
        with open(Config.FILE_PLAYER_LOGS_JSON, 'w', encoding='utf-8') as f:
            json.dump(output_data, f, indent=2, ensure_ascii=False)

        logger.info(f"💾 {Config.FILE_PLAYER_LOGS_JSON} kaydedildi")
        logger.info(
            f"📊 Toplam: {len(logs_list)} log | {output_data['metadata']['total_games']} maç | {output_data['metadata']['total_players']} oyuncu")
        logger.info(f"   🆕 Yeni: {new_count} | 🔄 Güncellenen: {updated_count}")

    def run(self):
        """Ana scraping döngüsü"""
        logger.info("🚀 Player Game Logs Scraper başlıyor...")

        # Mod açıklaması
        mode_descriptions = {
            0: "Full Scrape (Tüm maçları çek)",
            1: "Incremental (Sadece yeni maçları çek)",
            2: f"Incremental + Update Recent (Yeni + son {Config.LOGS_RECHECK_LAST_N_DAYS} günü güncelle)"
        }

        logger.info(f"⚙️  MODE: {Config.LOGS_MODE} - {mode_descriptions.get(Config.LOGS_MODE, 'Unknown')}")

        # Çekilecek maçları belirle
        games_to_scrape = self.get_games_to_scrape()

        if not games_to_scrape:
            logger.warning("⚠️ Çekilecek maç bulunamadı!")
            return

        logger.info(f"\n📋 {len(games_to_scrape)} maç çekilecek\n")

        all_new_logs = []

        # Maç döngüsü
        for idx, game in enumerate(games_to_scrape, 1):
            logger.info(
                f"[{idx}/{len(games_to_scrape)}] {game['game_id']} - {game['away_team_code']} @ {game['home_team_code']} ({game.get('game_date')})")

            # Browser restart kontrolü
            if idx > 1 and idx % Config.LOGS_RESTART_BROWSER_EVERY_N_GAMES == 0:
                logger.info(
                    f"🔄 {Config.LOGS_RESTART_BROWSER_EVERY_N_GAMES} maç tamamlandı, browser restart ediliyor...")
                self._init_browser()
                time.sleep(2)

            logs = self.scrape_box_score(game)
            all_new_logs.extend(logs)

            # Rate limiting - Random sleep
            if idx < len(games_to_scrape):
                sleep_time = random.uniform(Config.LOGS_RANDOM_SLEEP_MIN, Config.LOGS_RANDOM_SLEEP_MAX)
                time.sleep(sleep_time)

        logger.info(f"\n📊 Bu session'da {len(all_new_logs)} log çekildi")

        # Kaydet
        if all_new_logs:
            self.save_logs(all_new_logs)
        else:
            logger.warning("⚠️ Yeni log bulunamadı!")

    def close(self):
        """Driver'ı kapat"""
        if self.driver:
            try:
                self.driver.quit()
            except:
                pass
        logger.info("🔚 Scraper kapatıldı")


# ============================================================================
# 🎯 MAIN
# ============================================================================
if __name__ == "__main__":
    scraper = PlayerGameLogsScraper()

    try:
        scraper.run()
    finally:
        scraper.close()