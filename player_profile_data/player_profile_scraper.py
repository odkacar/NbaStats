"""
NBA Player Profile Scraper - Using nba_api
===========================================

nba_api kütüphanesi ile aktif oyuncuların profil verilerini çeker.

Toplanan veriler:
- player_id, player_name
- height, weight, position
- jersey_number, team_name, team_id
- draft_year, draft_round, draft_number
- country, school, birthdate
"""

import json
import time
import pandas as pd
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Optional
import logging

# nba_api imports
from nba_api.stats.static import players
from nba_api.stats.endpoints import commonplayerinfo

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


# ============================================================================
# 📋 KONFIGÜRASYON
# ============================================================================
class Config:
    """Scraper ayarları"""

    # Test modu
    TEST_MODE = False  # True: İlk (TEST_PLAYER_COUNT) oyuncu | False: Tüm aktif oyuncular
    TEST_PLAYER_COUNT = 20

    # Dosya ayarları
    OUTPUT_JSON = 'nba_player_profiles.json'

    # API rate limiting
    RATE_LIMIT_SLEEP = 0.6  # Her API call arasında bekleme (saniye)

    # Retry ayarları
    MAX_RETRIES = 3  # API hatası durumunda max retry sayısı
    RETRY_DELAY = 2  # Retry'lar arası bekleme (saniye)


# ============================================================================
# 🏀 PLAYER PROFILE SCRAPER
# ============================================================================
class PlayerProfileScraperAPI:
    """nba_api kullanarak oyuncu profil verilerini çeker"""

    def __init__(self, config=None):
        self.config = config or Config()
        logger.info("✅ PlayerProfileScraperAPI başlatıldı")

    def get_active_players(self) -> List[Dict]:
        """
        Tüm aktif NBA oyuncularını al

        Returns:
            List[Dict]: Aktif oyuncu listesi
        """
        logger.info("🔍 Aktif oyuncular alınıyor...")

        try:
            # Tüm oyuncuları al
            all_players = players.get_players()

            # Sadece aktif oyuncuları filtrele
            active_players = [p for p in all_players if p['is_active']]

            logger.info(f"✅ {len(active_players)} aktif oyuncu bulundu")

            # Test modu
            if self.config.TEST_MODE:
                active_players = active_players[:self.config.TEST_PLAYER_COUNT]
                logger.info(f"🧪 TEST MODE: İlk {len(active_players)} oyuncu işlenecek")

            return active_players

        except Exception as e:
            logger.error(f"❌ Aktif oyuncu listesi alma hatası: {e}")
            return []

    def get_player_info(self, player_id: int, retry_count: int = 0) -> Optional[Dict]:
        """
        Bir oyuncunun detaylı bilgilerini al

        Args:
            player_id: Oyuncu ID
            retry_count: Retry sayısı

        Returns:
            Dict: Oyuncu bilgileri veya None
        """
        try:
            # API call
            player_info = commonplayerinfo.CommonPlayerInfo(player_id=player_id)

            # DataFrame'den dict'e çevir
            info_df = player_info.common_player_info.get_data_frame()

            if info_df.empty:
                logger.warning(f"  ⚠️ Player {player_id} bilgisi boş")
                return None

            # İlk satırı dict'e çevir
            player_data = info_df.iloc[0].to_dict()

            # Rate limiting
            time.sleep(self.config.RATE_LIMIT_SLEEP)

            return player_data

        except Exception as e:
            logger.warning(f"  ⚠️ Player {player_id} bilgi alma hatası: {e}")

            # Retry logic
            if retry_count < self.config.MAX_RETRIES:
                logger.info(f"  🔄 Retry {retry_count + 1}/{self.config.MAX_RETRIES}...")
                time.sleep(self.config.RETRY_DELAY)
                return self.get_player_info(player_id, retry_count + 1)
            else:
                logger.error(f"  ❌ Player {player_id} - Max retry aşıldı")
                return None

    def parse_height(self, height_str: str) -> Optional[int]:
        """
        Height string'ini cm'ye çevir

        Args:
            height_str: "6-7" formatında height

        Returns:
            int: cm cinsinden boy veya None
        """
        if not height_str or pd.isna(height_str):
            return None

        try:
            # "6-7" → 6 feet 7 inches
            parts = str(height_str).split('-')
            if len(parts) == 2:
                feet = int(parts[0])
                inches = int(parts[1])
                cm = int((feet * 30.48) + (inches * 2.54))
                return cm
        except:
            pass

        return None

    def parse_weight(self, weight_str: str) -> Optional[int]:
        """
        Weight string'ini kg'ye çevir

        Args:
            weight_str: "200" formatında weight (lbs)

        Returns:
            int: kg cinsinden kilo veya None
        """
        if not weight_str or pd.isna(weight_str):
            return None

        try:
            lbs = int(float(weight_str))
            kg = int(lbs * 0.453592)
            return kg
        except:
            pass

        return None

    def transform_player_data(self, player_basic: Dict, player_detail: Dict) -> Dict:
        """
        API'den gelen raw verileri istediğimiz formata çevir

        Args:
            player_basic: get_players()'dan gelen basic bilgi
            player_detail: commonplayerinfo'dan gelen detaylı bilgi

        Returns:
            Dict: Transform edilmiş oyuncu verisi
        """
        transformed = {
            'player_id': str(player_detail.get('PERSON_ID', '')),
            'player_name': player_detail.get('DISPLAY_FIRST_LAST', ''),

            # Physical attributes
            'height': player_detail.get('HEIGHT', ''),
            'height_cm': self.parse_height(player_detail.get('HEIGHT', '')),
            'weight': player_detail.get('WEIGHT', ''),
            'weight_kg': self.parse_weight(player_detail.get('WEIGHT', '')),
            'position': player_detail.get('POSITION', ''),

            # Team info
            'team_id': str(player_detail.get('TEAM_ID', '')) if player_detail.get('TEAM_ID') else None,
            'team_name': player_detail.get('TEAM_NAME', ''),
            'team_abbreviation': player_detail.get('TEAM_ABBREVIATION', ''),
            'team_city': player_detail.get('TEAM_CITY', ''),
            'jersey_number': player_detail.get('JERSEY', ''),

            # Draft info
            'draft_year': player_detail.get('DRAFT_YEAR', ''),
            'draft_round': player_detail.get('DRAFT_ROUND', ''),
            'draft_number': player_detail.get('DRAFT_NUMBER', ''),

            # Personal info
            'country': player_detail.get('COUNTRY', ''),
            'school': player_detail.get('SCHOOL', ''),
            'birthdate': player_detail.get('BIRTHDATE', ''),

            # Career info
            'season_exp': player_detail.get('SEASON_EXP', ''),
            'roster_status': player_detail.get('ROSTER_STATUS', ''),
            'from_year': player_detail.get('FROM_YEAR', ''),
            'to_year': player_detail.get('TO_YEAR', ''),

            # Metadata
            'scraped_at': datetime.now().isoformat()
        }

        # Boş string'leri None'a çevir
        for key, value in transformed.items():
            if value == '' or value == 'null':
                transformed[key] = None

        return transformed

    def scrape_all_players(self) -> pd.DataFrame:
        """
        Tüm aktif oyuncuları scrape et ve DataFrame döndür

        Returns:
            pd.DataFrame: Oyuncu profil verileri
        """
        logger.info("\n" + "=" * 80)
        logger.info(f"🚀 {'TEST' if self.config.TEST_MODE else 'FULL'} MODE - Player Profile Scraping")
        logger.info("=" * 80 + "\n")

        # Aktif oyuncuları al
        active_players = self.get_active_players()

        if not active_players:
            logger.error("❌ Aktif oyuncu bulunamadı!")
            return pd.DataFrame()

        logger.info(f"\n📋 {len(active_players)} oyuncu işlenecek\n")

        all_player_data = []
        success_count = 0
        fail_count = 0

        # Her oyuncu için detaylı bilgi çek
        for idx, player in enumerate(active_players, 1):
            player_id = player['id']
            player_name = player['full_name']

            # Progress log
            if idx % 10 == 1 or idx == len(active_players):
                logger.info(f"📊 [{idx}/{len(active_players)}] {player_name} (ID: {player_id})")

            # Detaylı bilgi çek
            player_detail = self.get_player_info(player_id)

            if player_detail:
                # Transform et
                transformed_data = self.transform_player_data(player, player_detail)
                all_player_data.append(transformed_data)
                success_count += 1
            else:
                fail_count += 1

        # DataFrame oluştur
        df = pd.DataFrame(all_player_data)

        logger.info("\n" + "=" * 80)
        logger.info(f"✅ Scraping tamamlandı!")
        logger.info(f"   Başarılı: {success_count}")
        logger.info(f"   Başarısız: {fail_count}")
        logger.info(f"   Toplam: {len(df)} oyuncu")
        logger.info("=" * 80 + "\n")

        return df

    def save_to_json(self, df: pd.DataFrame):
        """
        DataFrame'i JSON olarak kaydet (player_id bazlı merge ile)

        Mantık:
        - Mevcut JSON varsa: player_id'leri merge et (güncelle)
        - Mevcut JSON yoksa: Yeni oluştur

        Args:
            df: Oyuncu profil DataFrame'i
        """
        if df.empty:
            logger.warning("⚠️ DataFrame boş, JSON kaydedilmedi")
            return

        try:
            output_path = Path(self.config.OUTPUT_JSON)

            # Yeni DataFrame'deki player_id'leri string'e cast et (type-safe)
            df = df.copy()
            df['player_id'] = df['player_id'].astype(str)

            # Mevcut JSON'u yükle
            if output_path.exists():
                logger.info(f"📂 Mevcut JSON bulundu: {output_path}")
                try:
                    existing_df = pd.read_json(output_path, orient='records')
                    logger.info(f"   ✅ {len(existing_df)} mevcut kayıt yüklendi")

                    # Mevcut DataFrame'deki player_id'leri de string'e cast et
                    existing_df['player_id'] = existing_df['player_id'].astype(str)

                    # Yeni ve mevcut player_id'leri set olarak al
                    new_player_ids = set(df['player_id'].astype(str))
                    existing_player_ids = set(existing_df['player_id'].astype(str))

                    # Mevcut veriden, yeni veride OLMAYAN kayıtları filtrele
                    existing_df_filtered = existing_df[~existing_df['player_id'].isin(new_player_ids)].copy()

                    # Merge: Mevcut (güncellenmeyen) + Yeni (güncellenenler)
                    merged_df = pd.concat([existing_df_filtered, df], ignore_index=True)

                    # CRITICAL: Duplicate kontrolü - player_id string olarak
                    merged_df['player_id'] = merged_df['player_id'].astype(str)
                    initial_count = len(merged_df)
                    merged_df = merged_df.drop_duplicates(subset=['player_id'], keep='last')

                    duplicates_removed = initial_count - len(merged_df)
                    if duplicates_removed > 0:
                        logger.warning(f"   ⚠️ {duplicates_removed} duplicate temizlendi")

                    # İstatistikler
                    updated_count = len(new_player_ids.intersection(existing_player_ids))
                    new_count = len(new_player_ids) - updated_count
                    unchanged_count = len(existing_player_ids) - updated_count

                    logger.info(f"   📊 Merge istatistikleri:")
                    logger.info(f"      🔄 Güncellenen: {updated_count}")
                    logger.info(f"      🆕 Yeni eklenen: {new_count}")
                    logger.info(f"      ⏸️  Değişmeyen: {unchanged_count}")
                    logger.info(f"      📊 Toplam son kayıt: {len(merged_df)}")

                    df = merged_df

                except Exception as e:
                    logger.warning(f"   ⚠️ Mevcut JSON okuma hatası: {e}")
                    logger.info(f"   📝 Yeni JSON oluşturulacak")
                    import traceback
                    traceback.print_exc()

            # JSON'a kaydet
            df.to_json(output_path, orient='records', indent=2)

            logger.info(f"💾 JSON kaydedildi: {output_path}")
            logger.info(f"   📁 Dosya: {output_path}")
            logger.info(f"   📊 Toplam kayıt: {len(df)}")

        except Exception as e:
            logger.error(f"❌ JSON kaydetme hatası: {e}")
            import traceback
            traceback.print_exc()


# ============================================================================
# 🎯 MAIN
# ============================================================================
if __name__ == "__main__":
    scraper = PlayerProfileScraperAPI()

    try:
        # Scrape
        df = scraper.scrape_all_players()

        if not df.empty:
            # DataFrame önizleme
            print("\n" + "=" * 150)
            print(f"📊 PLAYER PROFILE DATAFRAME ({len(df)} oyuncu)")
            print("=" * 150)

            # Pandas display ayarları
            pd.set_option('display.max_columns', None)
            pd.set_option('display.width', None)
            pd.set_option('display.max_colwidth', 30)
            pd.set_option('display.max_rows', 20)  # İlk 20 satır

            print("\nİLK 20 OYUNCU:")
            print(df.head(20).to_string(index=False))

            print("\n" + "=" * 150)
            print(f"📋 TOPLAM SÜTUNLAR: {len(df.columns)}")
            print("=" * 150)
            print("Sütun isimleri:")
            for i, col in enumerate(df.columns, 1):
                print(f"  {i:2d}. {col}")

            # İstatistikler
            print("\n" + "=" * 150)
            print("📊 İSTATİSTİKLER")
            print("=" * 150)
            print(f"Toplam oyuncu: {len(df)}")
            print(f"Takımlı oyuncu: {df['team_name'].notna().sum()}")
            print(f"Takımsız oyuncu: {df['team_name'].isna().sum()}")
            print(f"\nPozisyon dağılımı:")
            print(df['position'].value_counts().to_string())

            # JSON kaydet
            print("\n" + "=" * 150)
            print("💾 JSON kaydediliyor...")
            print("=" * 150)
            scraper.save_to_json(df)

            print("\n" + "=" * 150)
            print(f"✅ İşlem tamamlandı!")
            print(f"   📊 Toplam kayıt: {len(df)}")
            print(f"   📄 JSON: {Config.OUTPUT_JSON}")
            print("=" * 150 + "\n")

        else:
            print("\n❌ DataFrame boş!")

    except KeyboardInterrupt:
        logger.warning("\n⚠️ İşlem kullanıcı tarafından durduruldu")

    except Exception as e:
        logger.error(f"\n❌ Beklenmeyen hata: {e}")
        import traceback
        traceback.print_exc()