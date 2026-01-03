import requests
import os
import sys
from pathlib import Path

# Add root directory to sys.path to import config
sys.path.append(str(Path(__file__).resolve().parent.parent))

from config import Config

from datetime import datetime, timedelta, timezone
import pandas as pd
import logging
from typing import List, Dict, Optional
import time

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class NBAPlayerPropsScraper:
    def __init__(self):
        """THE ODDS API ile bağlantı kur"""
        self.api_key = Config.THE_ODDS_API_KEY
        self.base_url = Config.ODDS_API_BASE_URL

        if not self.api_key:
            raise ValueError("THE_ODDS_API_KEY environment variable gerekli!")

        # SADECE FanDuel'de mevcut olan NBA player props markets
        self.all_markets = [
            # Temel Stats
            'player_points',
            'player_rebounds',
            'player_assists',
            'player_threes',
            'player_blocks',
            'player_steals',
            'player_turnovers',

            # Kombinasyon Stats
            'player_blocks_steals',
            'player_points_rebounds_assists',
            'player_points_rebounds',
            'player_points_assists',
            'player_rebounds_assists',

            # Şut İstatistikleri
            'player_field_goals',
            'player_frees_made',
            'player_frees_attempts',

            # Q1 Stats
            'player_points_q1',
            'player_rebounds_q1',
            'player_assists_q1',

            # Special Props
            'player_first_basket',
            'player_first_team_basket',
            'player_double_double',
            'player_triple_double',
            'player_method_of_first_basket'
        ]

        self.bookmaker = 'fanduel'  # SADECE FanDuel

    def get_today_games(self) -> List[Dict]:
        """
        Bugünün NBA maçlarını al (USA EASTERN TIME'a göre)

        Returns:
            List[Dict]: Bugünün maçları
        """
        try:
            # Bugünün başı ve sonu (USA Eastern Time'a göre)
            now_utc = datetime.now(timezone.utc)
            # UTC'yi ET'ye çevir (-4 veya -5 saat - daylight saving time kontrol)
            et = timezone(timedelta(hours=-4))  # EDT (Daylight Saving)
            now_et = now_utc.astimezone(et)

            today_start_et = now_et.replace(hour=0, minute=0, second=0, microsecond=0)
            today_end_et = now_et.replace(hour=23, minute=59, second=59, microsecond=0)

            # UTC'ye geri çevir (API UTC istiyor)
            today_start_utc = today_start_et.astimezone(timezone.utc)
            today_end_utc = today_end_et.astimezone(timezone.utc)

            from_time = today_start_utc.strftime('%Y-%m-%dT%H:%M:%SZ')
            to_time = today_end_utc.strftime('%Y-%m-%dT%H:%M:%SZ')

            logger.info(f"📅 Bugünün maçları çekiliyor (EST/EDT)")
            logger.info(f"   UTC Range: {from_time} to {to_time}")

            endpoint = f"{self.base_url}/sports/basketball_nba/events"

            params = {
                'apiKey': self.api_key,
                'commenceTimeFrom': from_time,
                'commenceTimeTo': to_time
            }

            response = requests.get(endpoint, params=params, timeout=30)
            response.raise_for_status()

            games = response.json()
            logger.info(f"✅ {len(games)} maç bulundu")

            # API usage bilgisi
            remaining = response.headers.get('x-requests-remaining', 'N/A')
            used = response.headers.get('x-requests-used', 'N/A')
            logger.info(f"📊 API Usage - Used: {used}, Remaining: {remaining}")

            return games

        except Exception as e:
            logger.error(f"❌ Maç listesi hatası: {e}")
            return []

    def get_game_all_player_props(self, event_id: str, game_info: Dict) -> List[Dict]:
        """
        Bir maçın TÜM oyuncu bahislerini al (SADECE FanDuel'den)

        Args:
            event_id: Maç ID'si
            game_info: Maç bilgileri

        Returns:
            List[Dict]: Tüm oyuncu bahisleri
        """
        try:
            endpoint = f"{self.base_url}/sports/basketball_nba/events/{event_id}/odds"

            # TÜM markets'ı virgülle ayrılmış string olarak gönder
            markets_str = ','.join(self.all_markets)

            params = {
                'apiKey': self.api_key,
                'regions': 'us',
                'markets': markets_str,
                'oddsFormat': 'decimal',  # DECIMAL format (European)
                'bookmakers': self.bookmaker,  # SADECE FanDuel
                'includeLinks': 'false'
            }

            response = requests.get(endpoint, params=params, timeout=60)
            response.raise_for_status()

            game_data = response.json()
            props_data = []

            home_team = game_info.get('home_team')
            away_team = game_info.get('away_team')
            commence_time = game_info.get('commence_time')
            game_date = commence_time.split('T')[0] if commence_time else None

            logger.info(f"🎲 {home_team} vs {away_team} - FanDuel verisi çekiliyor...")

            # FanDuel bookmaker verilerini işle
            for bookmaker in game_data.get('bookmakers', []):
                bookmaker_key = bookmaker.get('key')
                bookmaker_title = bookmaker.get('title')

                # Her market için (player_points, player_assists vb.)
                for market in bookmaker.get('markets', []):
                    market_key = market.get('key')
                    last_update = market.get('last_update')

                    # Outcome'ları işle
                    for outcome in market.get('outcomes', []):
                        name = outcome.get('name')  # 'Over' / 'Under'
                        description = outcome.get('description')  # Oyuncu adı
                        price = outcome.get('price')  # Oran (Decimal format)
                        point = outcome.get('point')  # Line (23.5 gibi)

                        if description and price is not None and point is not None:
                            prop = {
                                'game_id': event_id,
                                'game_date': game_date,
                                'commence_time': commence_time,
                                'home_team': home_team,
                                'away_team': away_team,
                                'player_name': description.strip(),
                                'prop_type': market_key,
                                'bookmaker_name': bookmaker_title,
                                'bookmaker_key': bookmaker_key,
                                'line': point,
                                'odds': round(float(price), 2) if price else price,
                                'side': name,  # 'Over' veya 'Under'
                                'last_update': last_update
                            }
                            props_data.append(prop)

            if props_data:
                logger.info(f"✅ {len(props_data)} prop oran bulundu")
            else:
                logger.warning(f"⚠️ Hiç prop oran bulunamadı")

            return props_data

        except Exception as e:
            logger.error(f"❌ Game {event_id} props hatası: {e}")
            return []

    def scrape_all_todays_props(self) -> List[Dict]:
        """
        Bugünün TÜM oyuncu bahislerini çek (SADECE FanDuel'den)

        Returns:
            List[Dict]: Tüm oyuncu bahisleri
        """
        # Bugünün maçlarını al
        games = self.get_today_games()

        if not games:
            logger.warning("⚠️ Bugün maç yok!")
            return []

        all_props = []

        for idx, game in enumerate(games, 1):
            event_id = game.get('id')
            home_team = game.get('home_team')
            away_team = game.get('away_team')

            logger.info(f"\n📍 Maç {idx}/{len(games)}: {home_team} vs {away_team}")

            props = self.get_game_all_player_props(event_id, game)
            all_props.extend(props)

            # Rate limiting - API'ye fazla yük yüklemememek için
            if idx < len(games):
                time.sleep(0.5)

        logger.info(f"\n🎲 TOPLAM: {len(all_props)} oyuncu prop oran çekildi")
        return all_props

    def save_to_csv(self, props_data: List[Dict], filename: str = None) -> str:
        """
        Verileri CSV'ye kaydet (append mode - üzerine yazma)

        Args:
            props_data: Prop verileri
            filename: Dosya adı (default: nba_player_props_fanduel.csv)

        Returns:
            str: Dosya yolu
        """
        if filename is None:
            # betting_data klasörüne kaydet (odds_scraper.py'nin bulunduğu klasör)
            filename = str(Config.FILE_PROPS_CSV)

        # Sadece alt klasör varsa oluştur
        if os.path.dirname(filename):
            os.makedirs(os.path.dirname(filename), exist_ok=True)

        df = pd.DataFrame(props_data)

        # Kolon sırasını düzenle
        column_order = [
            'game_id', 'game_date', 'commence_time',
            'home_team', 'away_team',
            'player_name',
            'prop_type', 'side', 'line', 'odds',
            'bookmaker_name', 'bookmaker_key', 'last_update'
        ]

        # Mevcut kolonları al
        available_cols = [col for col in column_order if col in df.columns]
        df = df[available_cols]

        # Eğer dosya varsa, append mode'da yaz (header'sız)
        if os.path.exists(filename):
            logger.info(f"📝 Dosya var, veriler ekleniyor: {filename}")

            # Duplicate kontrol
            existing_df = pd.read_csv(filename)

            # game_id + player_name + prop_type + side kombinasyonuna göre duplicate kontrol
            new_rows = []
            for _, row in df.iterrows():
                # Mevcut veri içinde bu kombinasyon var mı kontrol et
                match = existing_df[
                    (existing_df['game_id'] == row['game_id']) &
                    (existing_df['player_name'] == row['player_name']) &
                    (existing_df['prop_type'] == row['prop_type']) &
                    (existing_df['side'] == row['side'])
                    ]

                if match.empty:
                    # Yeni veri, ekle
                    new_rows.append(row)

            if new_rows:
                new_df = pd.DataFrame(new_rows)
                # Append mode'da yaz (header'sız)
                new_df.to_csv(filename, mode='a', header=False, index=False, encoding='utf-8')
                logger.info(f"✅ {len(new_df)} yeni prop oran eklendi (toplam: {len(existing_df) + len(new_df)})")
            else:
                logger.info(f"ℹ️ Tüm veriler zaten var, hiçbir şey eklenmedi")
        else:
            # Yeni dosya oluştur (header ile)
            logger.info(f"📄 Yeni dosya oluşturuluyor: {filename}")
            df.to_csv(filename, index=False, encoding='utf-8')
            logger.info(f"✅ {len(df)} prop oran kaydedildi")

        logger.info(f"📁 Dosya: {filename}")

        return filename

    def run_full_scrape(self) -> str:
        """
        Tam scraping işlemini çalıştır
        """
        logger.info("=" * 70)
        logger.info("🎯 NBA PLAYER PROPS SCRAPER - FANDUEL")
        logger.info("=" * 70)
        logger.info(f"⏰ Başlangıç: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        logger.info(f"📚 Player Props Markets: {len(self.all_markets)} market")
        logger.info(f"📊 Bookmaker: FanDuel (SADECE)")
        logger.info("=" * 70)

        start_time = datetime.now()

        props = self.scrape_all_todays_props()

        elapsed = (datetime.now() - start_time).total_seconds()
        logger.info(f"\n⏱️ Toplam süre: {elapsed:.1f} saniye")

        if props:
            filepath = self.save_to_csv(props)

            # Özet istatistikler
            df = pd.read_csv(filepath)
            print("\n" + "=" * 70)
            print("📊 ÖZET İSTATİSTİKLER")
            print("=" * 70)
            print(f"🎲 Toplam Prop: {len(df)}")
            print(f"🎮 Benzersiz Maç: {df['game_id'].nunique()}")
            print(f"👥 Benzersiz Oyuncu: {df['player_name'].nunique()}")
            print(f"📈 Prop Türleri: {df['prop_type'].nunique()}")
            print(f"\nTürlere göre dağılım:")
            print(df['prop_type'].value_counts().to_string())
            print("=" * 70)

            return filepath
        else:
            logger.warning("⚠️ Hiç prop verisi alınamadı")
            return None


def main():
    scraper = NBAPlayerPropsScraper()
    filepath = scraper.run_full_scrape()

    if filepath:
        print(f"\n✅ Tamamlandı!\n📁 Dosya: {filepath}")
    else:
        print("\n❌ Başarısız!")


if __name__ == "__main__":
    main()