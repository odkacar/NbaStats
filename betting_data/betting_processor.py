# betting_data/betting_processor.py
import pandas as pd
import numpy as np
import json
from pathlib import Path
from datetime import datetime, timezone, timedelta
import logging
import unicodedata
import re
from typing import Optional, List

logger = logging.getLogger(__name__)


class NameNormalizer:
    """İsim normalizasyon araçları"""

    # İsim kısaltmaları mapping
    NICKNAME_MAP = {
        'nicolas': 'nic',
        'nic': 'nicolas',
        'herbert': 'herb',
        'herb': 'herbert',
        'ronald': 'ron',
        'ron': 'ronald',
        'carlton': 'bub',
        'bub': 'carlton',
        'alexander': 'alex',
        'alex': 'alexander',
        'anthony': 'tony',
        'tony': 'anthony',
        'christopher': 'chris',
        'chris': 'christopher',
        'daniel': 'dan',
        'dan': 'daniel',
        'matthew': 'matt',
        'matt': 'matthew',
        'michael': 'mike',
        'mike': 'michael',
        'robert': 'rob',
        'rob': 'robert',
        'william': 'will',
        'will': 'william',
        'charles': 'charlie',
        'charlie': 'charles',
        'joseph': 'joe',
        'joe': 'joseph',
    }

    @staticmethod
    def remove_accents(text: str) -> str:
        """Özel karakterleri temizle (ö→o, ç→c, ğ→g, vs.)"""
        nfd = unicodedata.normalize('NFD', text)
        ascii_text = ''.join(char for char in nfd if unicodedata.category(char) != 'Mn')
        return ascii_text

    @staticmethod
    def strict_normalize(text: str) -> str:
        """Sıkı normalizasyon: Tüm boşluk ve noktalama kaldır, lowercase"""
        text = text.lower()
        text = NameNormalizer.remove_accents(text)
        text = re.sub(r'[^a-z]', '', text)
        return text

    @staticmethod
    def remove_suffix(text: str) -> str:
        """Son ekleri kaldır (Jr, Jr., II, III, IV, V)"""
        # Jr. veya Jr kaldır
        text = re.sub(r'\s+Jr\.?$', '', text, flags=re.IGNORECASE)
        # Sr. veya Sr kaldır
        text = re.sub(r'\s+Sr\.?$', '', text, flags=re.IGNORECASE)
        # Roman rakamlarını kaldır (II, III, IV, V)
        text = re.sub(r'\s+[IVX]+$', '', text)
        return text.strip()

    @staticmethod
    def get_nickname_variants(text: str) -> List[str]:
        """İsmin farklı varyantlarını oluştur (nickname mapping)"""
        variants = [text]

        parts = text.split()
        if len(parts) < 2:
            return variants

        first_name = parts[0].lower()
        rest_of_name = ' '.join(parts[1:])

        if first_name in NameNormalizer.NICKNAME_MAP:
            nickname = NameNormalizer.NICKNAME_MAP[first_name]
            nickname_capitalized = nickname.capitalize()
            variant = f"{nickname_capitalized} {rest_of_name}"
            variants.append(variant)

        return variants


class BettingDataProcessor:
    # 🎯 NBA TAKIM İSİMLERİ MAPPING
    TEAM_NAME_MAPPING = {
        "Atlanta Hawks": "Hawks",
        "Boston Celtics": "Celtics",
        "Brooklyn Nets": "Nets",
        "Charlotte Hornets": "Hornets",
        "Chicago Bulls": "Bulls",
        "Cleveland Cavaliers": "Cavaliers",
        "Dallas Mavericks": "Mavericks",
        "Denver Nuggets": "Nuggets",
        "Detroit Pistons": "Pistons",
        "Golden State Warriors": "Warriors",
        "Houston Rockets": "Rockets",
        "Indiana Pacers": "Pacers",
        "Los Angeles Clippers": "Clippers",
        "Los Angeles Lakers": "Lakers",
        "Memphis Grizzlies": "Grizzlies",
        "Miami Heat": "Heat",
        "Milwaukee Bucks": "Bucks",
        "Minnesota Timberwolves": "Timberwolves",
        "New Orleans Pelicans": "Pelicans",
        "New York Knicks": "Knicks",
        "Oklahoma City Thunder": "Thunder",
        "Orlando Magic": "Magic",
        "Philadelphia 76ers": "76ers",
        "Phoenix Suns": "Suns",
        "Portland Trail Blazers": "Trail Blazers",
        "Sacramento Kings": "Kings",
        "San Antonio Spurs": "Spurs",
        "Toronto Raptors": "Raptors",
        "Utah Jazz": "Jazz",
        "Washington Wizards": "Wizards"
    }

    def __init__(self, nba_games_json_path: str = None, player_logs_json_path: str = None):
        """
        Betting data processor

        Args:
            nba_games_json_path: nba_games.json dosya yolu (opsiyonel)
            player_logs_json_path: nba_player_game_logs.json dosya yolu (opsiyonel)
        """
        if nba_games_json_path:
            self.games_json_path = Path(nba_games_json_path)
        else:
            self.games_json_path = Path(__file__).resolve().parent.parent / 'player_stats' / 'nba_games.json'

        if player_logs_json_path:
            self.player_logs_json_path = Path(player_logs_json_path)
        else:
            self.player_logs_json_path = Path(
                __file__).resolve().parent.parent / 'player_stats' / 'nba_player_game_logs.json'

        self.games_dict = self._load_games()

        # Advanced player matching lookup tables
        self.player_lookup = {}
        self.normalized_lookup = {}
        self.strict_lookup = {}
        self.suffix_removed_lookup = {}
        self.nickname_lookup = {}

        self._load_players()

    def normalize_team_name(self, team_full_name: str) -> str:
        """Tam takım ismini kısa isme çevir"""
        return self.TEAM_NAME_MAPPING.get(team_full_name, team_full_name)

    def _load_games(self) -> dict:
        """nba_games.json'u yükle"""
        try:
            if not self.games_json_path.exists():
                logger.warning(f"⚠️ nba_games.json bulunamadı: {self.games_json_path}")
                return {}

            with open(self.games_json_path, 'r', encoding='utf-8') as f:
                data = json.load(f)

            games_dict = {}
            for game in data.get('games', []):
                key = (game['away_team_name'], game['home_team_name'], game['game_date'])
                games_dict[key] = game['game_id']

            logger.info(f"✅ {len(games_dict)} maç yüklendi (nba_games.json)")
            return games_dict
        except Exception as e:
            logger.error(f"❌ nba_games.json yükleme hatası: {e}")
            return {}

    def _load_players(self):
        """
        nba_player_game_logs.json'dan gelişmiş player lookup'ları oluştur

        5 seviyeli matching:
        1. EXACT: Tam eşleşme
        2. NORMALIZED: Özel karakterler temizlenmiş
        3. STRICT: Nokta ve boşluklar temizlenmiş
        4. SUFFIX_REMOVED: Jr, II, III kaldırılmış
        5. NICKNAME: İsim varyantları (Nicolas→Nic, Herbert→Herb, Ronald→Ron)
        """
        try:
            if not self.player_logs_json_path.exists():
                logger.warning(f"⚠️ nba_player_game_logs.json bulunamadı")
                return

            with open(self.player_logs_json_path, 'r', encoding='utf-8') as f:
                data = json.load(f)

            logs = data.get('logs', [])

            # Unique player'ları topla
            players_dict = {}
            for log in logs:
                player_name = log.get('player_name')
                player_id = log.get('player_id')

                if player_name and player_id:
                    if player_name not in players_dict:
                        players_dict[player_name] = player_id

            logger.info(f"✅ {len(players_dict)} oyuncu yüklendi (nba_player_game_logs.json)")

            # Lookup dictionary'leri oluştur
            for player_name, player_id in players_dict.items():
                # 1. Exact lookup
                self.player_lookup[player_name] = player_id

                # 2. Normalized lookup (özel karakter temizlenmiş)
                normalized_name = NameNormalizer.remove_accents(player_name)
                if normalized_name not in self.normalized_lookup:
                    self.normalized_lookup[normalized_name] = player_id

                # 3. Strict lookup (nokta ve boşluk temizlenmiş)
                strict_name = NameNormalizer.strict_normalize(player_name)
                if strict_name not in self.strict_lookup:
                    self.strict_lookup[strict_name] = player_id

                # 4. Suffix removed lookup (Jr, II, III kaldırılmış)
                suffix_removed = NameNormalizer.remove_suffix(player_name)
                suffix_removed_strict = NameNormalizer.strict_normalize(suffix_removed)
                if suffix_removed_strict not in self.suffix_removed_lookup:
                    self.suffix_removed_lookup[suffix_removed_strict] = player_id

                # 5. Nickname lookup (önce suffix kaldır, sonra nickname varyantları)
                suffix_removed = NameNormalizer.remove_suffix(player_name)
                variants = NameNormalizer.get_nickname_variants(suffix_removed)
                for variant in variants:
                    variant_strict = NameNormalizer.strict_normalize(variant)
                    if variant_strict not in self.nickname_lookup:
                        self.nickname_lookup[variant_strict] = player_id

            logger.info(f"   📊 Lookup tables oluşturuldu (exact: {len(self.player_lookup)}, "
                        f"normalized: {len(self.normalized_lookup)}, strict: {len(self.strict_lookup)}, "
                        f"suffix_removed: {len(self.suffix_removed_lookup)}, nickname: {len(self.nickname_lookup)})")

        except Exception as e:
            logger.error(f"❌ nba_player_game_logs.json yükleme hatası: {e}")

    def match_player_id(self, player_name: str) -> Optional[str]:
        """
        Player name'i 5 seviyeli matching ile player_id'ye eşleştir

        Args:
            player_name: Bahis datasındaki oyuncu ismi

        Returns:
            player_id veya None
        """
        if not player_name or pd.isna(player_name):
            return None

        # Seviye 1: EXACT match
        if player_name in self.player_lookup:
            return self.player_lookup[player_name]

        # Seviye 2: NORMALIZED match (özel karakterler temizlenmiş)
        normalized_name = NameNormalizer.remove_accents(player_name)
        if normalized_name in self.normalized_lookup:
            return self.normalized_lookup[normalized_name]

        # Seviye 3: STRICT match (nokta ve boşluk temizlenmiş)
        strict_name = NameNormalizer.strict_normalize(player_name)
        if strict_name in self.strict_lookup:
            return self.strict_lookup[strict_name]

        # Seviye 4: SUFFIX REMOVED match (Jr, II, III kaldırılmış)
        suffix_removed = NameNormalizer.remove_suffix(player_name)
        suffix_removed_strict = NameNormalizer.strict_normalize(suffix_removed)
        if suffix_removed_strict in self.suffix_removed_lookup:
            return self.suffix_removed_lookup[suffix_removed_strict]

        # Seviye 5: NICKNAME match (önce suffix kaldır, sonra nickname kontrol)
        suffix_removed = NameNormalizer.remove_suffix(player_name)
        bet_variants = NameNormalizer.get_nickname_variants(suffix_removed)
        for variant in bet_variants:
            variant_strict = NameNormalizer.strict_normalize(variant)
            if variant_strict in self.nickname_lookup:
                return self.nickname_lookup[variant_strict]

        # Hiçbir şey bulunamadı
        return None

    def parse_commence_time_to_et(self, commence_time: str) -> str:
        """UTC → Eastern Time"""
        try:
            dt_utc = datetime.fromisoformat(commence_time.replace('Z', '+00:00'))
            dt_eastern = dt_utc - timedelta(hours=5)
            return dt_eastern.strftime('%Y-%m-%d')
        except:
            return commence_time.split('T')[0]

    def find_nba_game_id(self, away_team_full: str, home_team_full: str, commence_time: str) -> str:
        """nba_games.json'dan game_id bul"""
        away_team = self.normalize_team_name(away_team_full)
        home_team = self.normalize_team_name(home_team_full)
        game_date = self.parse_commence_time_to_et(commence_time)

        key = (away_team, home_team, game_date)
        return self.games_dict.get(key)

    def process_csv(self, df: pd.DataFrame) -> pd.DataFrame:
        """Betting CSV'sini işle"""
        logger.info(f"🧹 CSV işleniyor... ({len(df)} satır)")
        df = df.copy()

        # UTC → ET
        if 'commence_time' in df.columns:
            df['game_date_et'] = df['commence_time'].apply(self.parse_commence_time_to_et)

        # NBA game_id
        logger.info("🔍 NBA game_id eşleştiriliyor...")
        df['nba_game_id'] = df.apply(
            lambda row: self.find_nba_game_id(
                row.get('away_team', ''), row.get('home_team', ''), row.get('commence_time', '')
            ), axis=1
        )
        matched_games = df['nba_game_id'].notna().sum()
        logger.info(f"✅ {matched_games}/{len(df)} NBA game_id eşleşti")

        # Player ID - Gelişmiş matching
        logger.info("🔍 Player ID eşleştiriliyor (5-level matching)...")
        df['player_id'] = df['player_name'].apply(self.match_player_id)
        matched_players = df['player_id'].notna().sum()
        logger.info(f"✅ {matched_players}/{len(df)} player_id eşleşti")

        # Eşleşmeyen oyuncuları göster
        unmatched = df[df['player_id'].isna()]['player_name'].unique()
        if len(unmatched) > 0:
            logger.info(f"⚠️  {len(unmatched)} oyuncu eşleşmedi: {', '.join(unmatched[:10])}")
            if len(unmatched) > 10:
                logger.info(f"   ... ve {len(unmatched) - 10} oyuncu daha")

        # Kısa takım isimleri
        df['away_team_short'] = df['away_team'].apply(self.normalize_team_name)
        df['home_team_short'] = df['home_team'].apply(self.normalize_team_name)

        # Sayısal sütunlar
        for col in ['line', 'odds']:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors='coerce')

        # Sütun sıralaması
        priority = [
            'game_id', 'nba_game_id', 'game_date', 'game_date_et', 'commence_time',
            'away_team', 'home_team', 'away_team_short', 'home_team_short',
            'player_name', 'player_id', 'prop_type', 'line', 'side', 'odds',
            'bookmaker_name', 'bookmaker_key', 'last_update'
        ]
        available = [col for col in priority if col in df.columns]
        other = [col for col in df.columns if col not in priority]
        df = df[available + other]

        logger.info(f"✅ CSV işleme tamamlandı")
        return df

    def get_existing_prop_keys(self, json_path: str) -> set:
        """Mevcut JSON'daki prop key'lerini al"""
        try:
            if not Path(json_path).exists():
                return set()

            with open(json_path, 'r', encoding='utf-8') as f:
                data = json.load(f)

            existing_keys = set()
            for prop in data.get('props', []):
                key = (
                    prop.get('game_id'), prop.get('player_name'),
                    prop.get('prop_type'), prop.get('side'), prop.get('commence_time')
                )
                existing_keys.add(key)

            return existing_keys
        except:
            return set()

    def save_to_json(self, df: pd.DataFrame, output_path: str, incremental: bool = True):
        """DataFrame'i JSON olarak kaydet"""
        logger.info(f"💾 JSON kaydediliyor: {output_path}")

        if incremental and Path(output_path).exists():
            existing_keys = self.get_existing_prop_keys(output_path)

            if existing_keys:
                new_records = []
                skipped = 0

                for _, row in df.iterrows():
                    key = (
                        row.get('game_id'), row.get('player_name'),
                        row.get('prop_type'), row.get('side'), row.get('commence_time')
                    )

                    if key not in existing_keys:
                        new_records.append(row)
                    else:
                        skipped += 1

                if not new_records:
                    logger.info("✅ Tüm kayıtlar zaten mevcut, yeni kayıt yok")
                    return

                logger.info(f"🆕 {len(new_records)} yeni, {skipped} duplicate atlandı")

                with open(output_path, 'r', encoding='utf-8') as f:
                    existing_data = json.load(f)

                df = pd.concat([
                    pd.DataFrame(existing_data['props']),
                    pd.DataFrame(new_records)
                ], ignore_index=True)

        # Metadata
        metadata = {
            'total_props': len(df),
            'unique_odds_api_games': df['game_id'].nunique(),
            'unique_nba_games': df['nba_game_id'].nunique(),
            'unique_players': df['player_name'].nunique(),
            'prop_types': sorted(df['prop_type'].unique().tolist()),
            'last_updated': datetime.now().isoformat()
        }

        output_data = {
            'metadata': metadata,
            'props': df.to_dict(orient='records')
        }

        # NaN → None
        def convert_nan(obj):
            if isinstance(obj, dict):
                return {k: convert_nan(v) for k, v in obj.items()}
            elif isinstance(obj, list):
                return [convert_nan(v) for v in obj]
            elif isinstance(obj, float) and pd.isna(obj):
                return None
            return obj

        output_data = convert_nan(output_data)

        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(output_data, f, indent=2, ensure_ascii=False)

        logger.info(f"✅ JSON kaydedildi: {metadata['total_props']} prop")


def process_betting_csv(input_csv: str, output_json: str = None, incremental: bool = True):
    """
    Betting CSV'yi işle ve JSON olarak kaydet

    Args:
        input_csv: Input CSV path
        output_json: Output JSON path
        incremental: Incremental mode

    Returns:
        str: Output JSON path
    """
    if output_json is None:
        csv_dir = Path(input_csv).parent
        output_json = str(csv_dir / 'nba_player_props.json')

    logger.info(f"📂 CSV okunuyor: {input_csv}")

    try:
        df = pd.read_csv(input_csv)
        logger.info(f"✅ {len(df)} satır okundu")
    except FileNotFoundError:
        logger.error(f"❌ CSV bulunamadı: {input_csv}")
        return None

    processor = BettingDataProcessor()
    df_clean = processor.process_csv(df)
    processor.save_to_json(df_clean, output_json, incremental=incremental)

    return output_json