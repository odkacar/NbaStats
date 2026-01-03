"""
NBA Team Opponent Profile Scraper
==================================

1. https://www.nba.com/teams → Tüm team_id'leri topla
2. Her team için https://www.nba.com/stats/team/{team_id}/opponent → Opponent Stats çek
3. JSON'a kaydet
"""

import time
import json
import pandas as pd
from pathlib import Path
from datetime import datetime
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options
import logging
import re

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


# ============================================================================
# 📋 KONFIGÜRASYON
# ============================================================================
class Config:
    """Scraper ayarları"""

    # Dosya ayarları
    OUTPUT_JSON = 'nba_team_opp_profiles.json'

    # Selenium ayarları
    HEADLESS = True
    PAGE_LOAD_WAIT = 15  # Bazı sayfalar yavaş yükleniyor
    RATE_LIMIT_SLEEP = 2

    # Test modu
    TEST_MODE = False  # True: İlk 5 takım | False: Tüm takımlar
    TEST_TEAM_COUNT = 5


# ============================================================================
# 🏀 TEAM OPPONENT PROFILE SCRAPER
# ============================================================================
class TeamOpponentProfileScraper:
    def __init__(self, config=None):
        self.config = config or Config()

        chrome_options = Options()
        if self.config.HEADLESS:
            chrome_options.add_argument('--headless')
        chrome_options.add_argument('--disable-gpu')
        chrome_options.add_argument('--no-sandbox')
        chrome_options.add_argument('--disable-dev-shm-usage')
        chrome_options.add_argument('--window-size=1920,1080')
        chrome_options.add_argument('user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36')

        self.driver = webdriver.Chrome(options=chrome_options)
        self.wait = WebDriverWait(self.driver, self.config.PAGE_LOAD_WAIT)

        logger.info("✅ Browser başlatıldı")

    def get_all_team_ids(self) -> list:
        """https://www.nba.com/teams sayfasından tüm team_id'leri topla"""
        url = "https://www.nba.com/teams"
        logger.info(f"🔍 {url} açılıyor...")

        try:
            self.driver.get(url)
            time.sleep(3)

            team_links_divs = self.driver.find_elements(By.CSS_SELECTOR, 'div.TeamFigure_tfLinks__gwWFj')
            logger.info(f"📊 {len(team_links_divs)} takım bulundu")

            teams = []

            for div in team_links_divs:
                try:
                    profile_link = div.find_element(By.CSS_SELECTOR, 'a[href*="/team/"]')
                    href = profile_link.get_attribute('href')

                    if '/team/' in href:
                        path = href.split('/team/')[-1]
                        parts = path.split('/')

                        if len(parts) >= 2:
                            team_id = parts[0]
                            team_slug = parts[1]

                            team_data = {
                                'team_id': team_id,
                                'team_slug': team_slug,
                                'opponent_url': f"https://www.nba.com/stats/team/{team_id}/opponent"
                            }

                            teams.append(team_data)
                            logger.info(f"  ✅ {team_slug.upper()} - ID: {team_id}")

                except Exception as e:
                    logger.warning(f"  ⚠️ Link parse hatası: {e}")
                    continue

            logger.info(f"\n✅ Toplam {len(teams)} takım ID'si toplandı")

            # Test modu
            if self.config.TEST_MODE:
                teams = teams[:self.config.TEST_TEAM_COUNT]
                logger.info(f"🧪 TEST MODU: İlk {len(teams)} takım işlenecek")

            return teams

        except Exception as e:
            logger.error(f"❌ Team ID toplama hatası: {e}")
            return []

    def scrape_team_opponent_stats(self, team_id: str, team_slug: str, opponent_url: str) -> dict:
        """Bir takımın opponent stats sayfasından veri çek"""
        logger.info(f"🔍 {team_slug.upper()} - Opponent Stats sayfası açılıyor...")

        try:
            self.driver.get(opponent_url)

            # Explicit wait - tablo yüklenene kadar bekle
            try:
                table = self.wait.until(
                    EC.presence_of_element_located((By.CSS_SELECTOR, 'table.Crom_table__p1iZz'))
                )
                logger.info(f"  ✅ Tablo yüklendi")
            except Exception as e:
                logger.error(f"  ❌ Tablo yüklenemedi (timeout): {e}")
                return None

            # Team full name - \n temizle
            team_full_name = None
            try:
                name_div = self.driver.find_element(By.CSS_SELECTOR, 'div.TeamHeader_name__MmHlP')
                team_full_name = name_div.text.strip().replace('\n', ' ')
            except Exception as e:
                logger.warning(f"  ⚠️ Team name bulunamadı: {e}")

            # Team standing ve conference
            team_standing = None
            team_conference = None
            try:
                record_div = self.driver.find_element(By.CSS_SELECTOR, 'div.TeamHeader_record__wzofp')
                record_text = record_div.text

                # Standing: "14th" → 14
                standing_match = re.search(r'(\d+)(st|nd|rd|th)', record_text)
                if standing_match:
                    team_standing = int(standing_match.group(1))

                # Conference
                if 'East' in record_text:
                    team_conference = 'East'
                elif 'West' in record_text:
                    team_conference = 'West'

            except Exception as e:
                logger.warning(f"  ⚠️ Standing/Conference bulunamadı: {e}")

            # Stats tablosu
            stats_data = {
                'team_id': team_id,
                'team_slug': team_slug,
                'team_full_name': team_full_name,
                'team_standing': team_standing,
                'team_conference': team_conference,
            }

            try:
                # Tablo zaten yüklendi (yukarıda wait ile)
                logger.info(f"  🔍 Header'lar alınıyor...")

                # Tablonun içindeki thead'i al
                thead = table.find_element(By.CSS_SELECTOR, 'thead')
                headers_th = thead.find_elements(By.TAG_NAME, 'th')
                logger.info(f"  📋 {len(headers_th)} header bulundu")

                # Header isimlerini ve field'larını topla
                headers = []
                for idx, th in enumerate(headers_th):
                    field = th.get_attribute('field')
                    if field:
                        # Field varsa kullan (Overall, GP, MIN, PTS, vs.)
                        # Overall'i Season olarak değiştir
                        if field == 'Overall':
                            headers.append('Season')
                            logger.info(f"    [{idx}] Field: Overall → Season")
                        else:
                            headers.append(field)
                            logger.info(f"    [{idx}] Field: {field}")
                    else:
                        # Field yok - text'i al
                        text = th.text.strip()
                        if text:
                            # Text varsa onu kullan (örn: "WIN%", "+/-")
                            headers.append(text)
                            logger.info(f"    [{idx}] Field yok - Text '{text}' kullanıldı")
                        else:
                            # Ne field ne text var
                            headers.append(f'COL_{idx}')
                            logger.info(f"    [{idx}] Field ve text yok - COL_{idx} olarak atandı")

                logger.info(f"  ✅ Toplam {len(headers)} header: {headers}")

                # Tablo body'sinden değerleri al - aynı tablodan
                logger.info(f"  🔍 Body rows alınıyor...")
                tbody = table.find_element(By.CSS_SELECTOR, 'tbody.Crom_body__UYOcU')
                rows = tbody.find_elements(By.TAG_NAME, 'tr')
                logger.info(f"  📊 {len(rows)} row bulundu")

                if rows:
                    first_row = rows[0]
                    tds = first_row.find_elements(By.TAG_NAME, 'td')
                    logger.info(f"  📊 İlk row'da {len(tds)} td bulundu")

                    # TD sayısı header sayısından farklıysa uyar
                    if len(tds) != len(headers):
                        logger.warning(f"  ⚠️ TD sayısı ({len(tds)}) != Header sayısı ({len(headers)})")

                    for i, td in enumerate(tds):
                        if i < len(headers):
                            header = headers[i]

                            # Değeri al - <a> tag içinde olabilir
                            try:
                                # Önce <a> tag'i var mı kontrol et
                                link = td.find_element(By.TAG_NAME, 'a')
                                value = link.text.strip()
                            except:
                                # <a> tag yok, direkt text al
                                value = td.text.strip()

                            # Değeri parse et
                            if value == '' or value == '-':
                                parsed_value = None
                            else:
                                # Sayı parse
                                try:
                                    # Nokta varsa float
                                    if '.' in value:
                                        parsed_value = float(value)
                                    # Eksi işareti varsa (negative) float veya int
                                    elif value.startswith('-'):
                                        if '.' in value:
                                            parsed_value = float(value)
                                        else:
                                            parsed_value = int(value)
                                    # Sade sayı ise int
                                    else:
                                        parsed_value = int(value)
                                except ValueError:
                                    # Parse edilemezse string olarak bırak
                                    parsed_value = value

                            stats_data[header] = parsed_value
                            logger.info(f"    [{i}] {header}: {parsed_value}")

                logger.info(f"  ✅ {team_slug.upper()} - {len(stats_data)} alan toplandı")

            except Exception as e:
                logger.error(f"  ❌ Stats tablosu parse hatası: {e}")
                import traceback
                traceback.print_exc()

            return stats_data

        except Exception as e:
            logger.error(f"❌ {team_slug.upper()} opponent stats hatası: {e}")
            return None

    def scrape_all_teams(self) -> pd.DataFrame:
        """Tüm takımları scrape et ve DataFrame döndür"""
        logger.info("\n" + "=" * 80)
        logger.info("🚀 Tüm takımlar opponent stats scraping başlıyor...")
        logger.info("=" * 80 + "\n")

        # Team ID'lerini topla
        teams = self.get_all_team_ids()

        if not teams:
            logger.error("❌ Takım ID'si bulunamadı!")
            return pd.DataFrame()

        # Her takımın opponent stats'ını çek
        all_team_data = []

        for idx, team in enumerate(teams, 1):
            logger.info(f"\n[{idx}/{len(teams)}] {team['team_slug'].upper()} işleniyor...")

            stats = self.scrape_team_opponent_stats(
                team['team_id'],
                team['team_slug'],
                team['opponent_url']
            )

            if stats:
                all_team_data.append(stats)

            # Rate limiting
            if idx < len(teams):
                time.sleep(self.config.RATE_LIMIT_SLEEP)

        # DataFrame oluştur
        df = pd.DataFrame(all_team_data)

        logger.info("\n" + "=" * 80)
        logger.info(f"✅ Scraping tamamlandı! {len(df)} takım")
        logger.info("=" * 80)

        return df

    def close(self):
        """Browser'ı kapat"""
        try:
            self.driver.quit()
        except:
            pass
        logger.info("🔚 Browser kapatıldı")


# ============================================================================
# 💾 JSON İŞLEMLERİ
# ============================================================================
def load_existing_json(json_path: str) -> pd.DataFrame:
    """Var olan JSON dosyasını oku"""
    if Path(json_path).exists():
        logger.info(f"📂 Var olan JSON bulundu: {json_path}")
        try:
            df = pd.read_json(json_path, orient='records')
            logger.info(f"✅ {len(df)} kayıt yüklendi")
            return df
        except Exception as e:
            logger.warning(f"⚠️ JSON okuma hatası: {e}")
            return pd.DataFrame()
    else:
        logger.info(f"📂 JSON dosyası bulunamadı: {json_path}")
        return pd.DataFrame()


def merge_team_data(existing_df: pd.DataFrame, new_df: pd.DataFrame) -> pd.DataFrame:
    """
    Var olan ve yeni DataFrame'leri birleştir
    team_id + Season kombinasyonu unique key
    Strateji: Mevcut veriden güncellenecek kayıtları çıkar, yeni veriyi ekle
    """
    if existing_df.empty:
        logger.info("📊 Var olan veri yok, tüm yeni veriler kaydedilecek")
        return new_df

    logger.info(f"🔄 Merge işlemi başlıyor...")
    logger.info(f"   Var olan kayıt: {len(existing_df)}")
    logger.info(f"   Yeni kayıt: {len(new_df)}")

    # Yeni verinin team_id + Season kombinasyonlarını tuple set olarak al
    new_keys = set(
        zip(new_df['team_id'].astype(str), new_df['Season'].astype(str))
    )

    # Mevcut veriden, bu kombinasyonlara sahip OLMAYAN kayıtları filtrele
    existing_keys = list(
        zip(existing_df['team_id'].astype(str), existing_df['Season'].astype(str))
    )

    # Hangi indexleri tutacağız - yeni verinin keylerinde OLMAYAN
    keep_indices = [i for i, key in enumerate(existing_keys) if key not in new_keys]

    filtered_existing = existing_df.iloc[keep_indices].copy()

    logger.info(f"   Silinen (güncellenecek) kayıt: {len(existing_df) - len(filtered_existing)}")

    # Filtrelenmiş mevcut veri + yeni veri
    combined_df = pd.concat([filtered_existing, new_df], ignore_index=True)

    # Son kontrol: Her ihtimale karşı duplicate kontrolü
    initial_count = len(combined_df)
    combined_df = combined_df.drop_duplicates(
        subset=['team_id', 'Season'],
        keep='last'
    )

    if len(combined_df) < initial_count:
        logger.warning(f"   ⚠️ Drop_duplicates ile {initial_count - len(combined_df)} duplicate daha temizlendi")

    logger.info(f"✅ Merge tamamlandı: {len(combined_df)} kayıt")
    logger.info(f"   Eklenen/Güncellenen: {len(new_df)}")
    logger.info(f"   Değişmeyen: {len(filtered_existing)}")

    return combined_df


def save_to_json(df: pd.DataFrame, json_path: str):
    """DataFrame'i JSON olarak kaydet"""
    try:
        # JSON'a kaydet - orient='records' ile list of dicts
        df.to_json(json_path, orient='records', indent=2)
        logger.info(f"💾 JSON kaydedildi: {json_path}")
        logger.info(f"   Toplam kayıt: {len(df)}")
    except Exception as e:
        logger.error(f"❌ JSON kaydetme hatası: {e}")


# ============================================================================
# 🎯 MAIN
# ============================================================================
if __name__ == "__main__":
    scraper = TeamOpponentProfileScraper()

    try:
        # 1. Var olan JSON'u yükle
        existing_df = load_existing_json(Config.OUTPUT_JSON)

        # 2. Yeni takımları scrape et
        new_df = scraper.scrape_all_teams()

        if not new_df.empty:
            # 3. Var olan ve yeni verileri merge et
            final_df = merge_team_data(existing_df, new_df)

            # 4. DataFrame'i göster
            print("\n" + "=" * 150)
            print(f"📊 OPPONENT STATS DATAFRAME ÖNİZLEME ({len(final_df)} takım)")
            print("=" * 150)

            # Pandas display ayarları - TÜM SÜTUNLARI GÖSTER
            pd.set_option('display.max_columns', None)
            pd.set_option('display.width', None)
            pd.set_option('display.max_colwidth', 30)
            pd.set_option('display.max_rows', None)

            print(final_df.to_string())

            print("\n" + "=" * 150)
            print(f"📋 TOPLAM SÜTUNLAR: {len(final_df.columns)}")
            print("=" * 150)
            print("Sütun isimleri:")
            for i, col in enumerate(final_df.columns, 1):
                print(f"  {i:2d}. {col}")

            # 5. JSON olarak kaydet
            print("\n" + "=" * 150)
            print("💾 Dosya kaydediliyor...")
            print("=" * 150)

            save_to_json(final_df, Config.OUTPUT_JSON)

            print("\n" + "=" * 150)
            print(f"✅ İşlem tamamlandı!")
            print(f"   📊 Toplam kayıt: {len(final_df)}")
            print(f"   📄 JSON: {Config.OUTPUT_JSON}")
            print("=" * 150)

        else:
            print("\n❌ DataFrame boş!")

    finally:
        scraper.close()