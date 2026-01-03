"""
Test Betting Processor - Advanced Name Matching
================================================

Bu script player name eşleştirme problemlerini debug etmek için kullanılır.
Farklı normalizasyon seviyelerinde eşleştirme yapar:

1. EXACT: Tam eşleşme
2. NORMALIZED: Özel karakterler temizlenmiş (ö→o, ç→c, ğ→g, vs.)
3. STRICT: Nokta ve boşluklar temizlenmiş
4. SUFFIX_REMOVED: Jr, II, III, IV gibi son ekler kaldırılmış
5. NICKNAME: İsim kısaltmaları (önce suffix kaldır, sonra nickname kontrol)

KULLANIM:
---------
betting_data/ klasöründen çalıştırın:
    python 00_test_betting_processor.py
"""

import json
import pandas as pd
from pathlib import Path
import unicodedata
import re
from typing import Dict, Optional, Tuple, List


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
        """
        Özel karakterleri temizle (ö→o, ç→c, ğ→g, vs.)

        Örnek:
            "Luka Dončić" → "Luka Doncic"
            "Dāvis Bertāns" → "Davis Bertans"
        """
        nfd = unicodedata.normalize('NFD', text)
        ascii_text = ''.join(char for char in nfd if unicodedata.category(char) != 'Mn')
        return ascii_text

    @staticmethod
    def remove_punctuation(text: str) -> str:
        """
        Noktalama işaretlerini kaldır

        Örnek:
            "A.J. Green" → "AJ Green"
            "Jabari Smith Jr." → "Jabari Smith Jr"
        """
        text = text.replace('.', '')
        text = text.replace(',', '')
        return text

    @staticmethod
    def strict_normalize(text: str) -> str:
        """
        Sıkı normalizasyon: Tüm boşluk ve noktalama kaldır, lowercase

        Örnek:
            "A.J. Green" → "ajgreen"
            "Kelly Oubre Jr" → "kellyoubrejr"
        """
        text = text.lower()
        text = NameNormalizer.remove_accents(text)
        text = re.sub(r'[^a-z]', '', text)
        return text

    @staticmethod
    def remove_suffix(text: str) -> str:
        """
        Son ekleri kaldır (Jr, Jr., II, III, IV, V)

        Örnek:
            "Derrick Jones Jr." → "Derrick Jones"
            "Jimmy Butler III" → "Jimmy Butler"
            "Isaiah Stewart II" → "Isaiah Stewart"
            "Ronald Holland II" → "Ronald Holland"
        """
        # Jr. veya Jr kaldır
        text = re.sub(r'\s+Jr\.?$', '', text, flags=re.IGNORECASE)
        # Sr. veya Sr kaldır
        text = re.sub(r'\s+Sr\.?$', '', text, flags=re.IGNORECASE)
        # Roman rakamlarını kaldır (II, III, IV, V)
        text = re.sub(r'\s+[IVX]+$', '', text)
        return text.strip()

    @staticmethod
    def get_nickname_variants(text: str) -> List[str]:
        """
        İsmin farklı varyantlarını oluştur (nickname mapping)

        Örnek:
            "Nicolas Claxton" → ["Nicolas Claxton", "Nic Claxton"]
            "Herbert Jones" → ["Herbert Jones", "Herb Jones"]
            "Ronald Holland" → ["Ronald Holland", "Ron Holland"]
        """
        variants = [text]

        # İlk kelimeyi al (first name)
        parts = text.split()
        if len(parts) < 2:
            return variants

        first_name = parts[0].lower()
        rest_of_name = ' '.join(parts[1:])

        # Nickname map'ten kontrol et
        if first_name in NameNormalizer.NICKNAME_MAP:
            nickname = NameNormalizer.NICKNAME_MAP[first_name]
            # İlk harfi büyük yap
            nickname_capitalized = nickname.capitalize()
            variant = f"{nickname_capitalized} {rest_of_name}"
            variants.append(variant)

        return variants


class PlayerMatcher:
    """Gelişmiş player eşleştirme"""

    def __init__(self, nba_players_json_path: str):
        """
        Args:
            nba_players_json_path: nba_player_game_logs.json dosyasının yolu
        """
        self.nba_players_json_path = Path(nba_players_json_path)
        self.player_lookup = {}  # {player_name: player_id}
        self.normalized_lookup = {}  # {normalized_name: (original_name, player_id)}
        self.strict_lookup = {}  # {strict_normalized_name: (original_name, player_id)}
        self.suffix_removed_lookup = {}  # {name_without_suffix: (original_name, player_id)}
        self.nickname_lookup = {}  # {nickname_variant: (original_name, player_id)}

        self._load_nba_players()

    def _load_nba_players(self):
        """NBA players JSON'unu yükle ve lookup dictionary'leri oluştur"""
        print(f"📂 NBA Players verisi yükleniyor: {self.nba_players_json_path}")

        with open(self.nba_players_json_path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        logs = data.get('logs', [])
        print(f"   ✅ {len(logs)} log yüklendi")

        # Unique player'ları topla
        players_dict = {}
        for log in logs:
            player_name = log.get('player_name')
            player_id = log.get('player_id')

            if player_name and player_id:
                if player_name not in players_dict:
                    players_dict[player_name] = player_id

        print(f"   📊 {len(players_dict)} unique player bulundu")

        # Lookup dictionary'leri oluştur
        for player_name, player_id in players_dict.items():
            # 1. Exact lookup
            self.player_lookup[player_name] = player_id

            # 2. Normalized lookup (özel karakter temizlenmiş)
            normalized_name = NameNormalizer.remove_accents(player_name)
            if normalized_name not in self.normalized_lookup:
                self.normalized_lookup[normalized_name] = (player_name, player_id)

            # 3. Strict lookup (nokta ve boşluk temizlenmiş)
            strict_name = NameNormalizer.strict_normalize(player_name)
            if strict_name not in self.strict_lookup:
                self.strict_lookup[strict_name] = (player_name, player_id)

            # 4. Suffix removed lookup (Jr, II, III kaldırılmış)
            suffix_removed = NameNormalizer.remove_suffix(player_name)
            suffix_removed_strict = NameNormalizer.strict_normalize(suffix_removed)
            if suffix_removed_strict not in self.suffix_removed_lookup:
                self.suffix_removed_lookup[suffix_removed_strict] = (player_name, player_id)

            # 5. Nickname lookup (önce suffix kaldır, sonra nickname varyantları oluştur)
            # ÖNEMLİ: Önce suffix'i kaldır (Ronald Holland II → Ronald Holland)
            suffix_removed = NameNormalizer.remove_suffix(player_name)
            # Sonra nickname varyantlarını oluştur (Ronald Holland → [Ronald Holland, Ron Holland])
            variants = NameNormalizer.get_nickname_variants(suffix_removed)
            for variant in variants:
                variant_strict = NameNormalizer.strict_normalize(variant)
                if variant_strict not in self.nickname_lookup:
                    self.nickname_lookup[variant_strict] = (player_name, player_id)

        print(f"   📊 Exact lookup: {len(self.player_lookup)} kayıt")
        print(f"   📊 Normalized lookup: {len(self.normalized_lookup)} kayıt")
        print(f"   📊 Strict lookup: {len(self.strict_lookup)} kayıt")
        print(f"   📊 Suffix removed lookup: {len(self.suffix_removed_lookup)} kayıt")
        print(f"   📊 Nickname lookup: {len(self.nickname_lookup)} kayıt")

    def match_player(self, bet_player_name: str) -> Tuple[Optional[str], Optional[str]]:
        """
        Player name'i eşleştir (5 seviyeli deneme)

        Args:
            bet_player_name: Bahis datasındaki oyuncu ismi

        Returns:
            (player_id, match_method) tuple
            match_method: 'EXACT', 'NORMALIZED', 'STRICT', 'SUFFIX_REMOVED', 'NICKNAME', veya None
        """
        # Seviye 1: EXACT match
        if bet_player_name in self.player_lookup:
            return self.player_lookup[bet_player_name], 'EXACT'

        # Seviye 2: NORMALIZED match (özel karakterler temizlenmiş)
        normalized_bet_name = NameNormalizer.remove_accents(bet_player_name)
        if normalized_bet_name in self.normalized_lookup:
            _, player_id = self.normalized_lookup[normalized_bet_name]
            return player_id, 'NORMALIZED'

        # Seviye 3: STRICT match (nokta ve boşluk temizlenmiş)
        strict_bet_name = NameNormalizer.strict_normalize(bet_player_name)
        if strict_bet_name in self.strict_lookup:
            _, player_id = self.strict_lookup[strict_bet_name]
            return player_id, 'STRICT'

        # Seviye 4: SUFFIX REMOVED match (Jr, II, III kaldırılmış)
        suffix_removed_bet = NameNormalizer.remove_suffix(bet_player_name)
        suffix_removed_bet_strict = NameNormalizer.strict_normalize(suffix_removed_bet)
        if suffix_removed_bet_strict in self.suffix_removed_lookup:
            _, player_id = self.suffix_removed_lookup[suffix_removed_bet_strict]
            return player_id, 'SUFFIX_REMOVED'

        # Seviye 5: NICKNAME match (önce suffix kaldır, sonra nickname kontrol)
        # ÖNEMLİ: Önce bet name'den suffix'i kaldır (Ron Holland → Ron Holland, zaten yok ama)
        suffix_removed_bet = NameNormalizer.remove_suffix(bet_player_name)
        # Sonra nickname varyantları oluştur (Ron Holland → [Ron Holland, Ronald Holland])
        bet_variants = NameNormalizer.get_nickname_variants(suffix_removed_bet)
        for variant in bet_variants:
            variant_strict = NameNormalizer.strict_normalize(variant)
            if variant_strict in self.nickname_lookup:
                _, player_id = self.nickname_lookup[variant_strict]
                return player_id, 'NICKNAME'

        # Hiçbir şey bulunamadı
        return None, None


def test_player_matching():
    """
    Player eşleştirmeyi test et ve sonuçları kaydet
    """
    print("\n" + "=" * 80)
    print("🧪 PLAYER MATCHING TEST")
    print("=" * 80)

    # Script'in bulunduğu dizini bul
    script_dir = Path(__file__).parent

    # Dosya path'leri
    csv_path = script_dir / 'nba_player_props_fanduel.csv'
    json_path = script_dir.parent / 'player_stats' / 'nba_player_game_logs.json'
    output_csv = script_dir / 'player_matching_test.csv'

    print(f"\n📁 Dosya yolları:")
    print(f"   CSV:    {csv_path}")
    print(f"   JSON:   {json_path}")
    print(f"   Output: {output_csv}")

    # Dosya varlık kontrolleri
    if not csv_path.exists():
        print(f"\n❌ CSV bulunamadı: {csv_path}")
        return None

    if not json_path.exists():
        print(f"\n❌ JSON bulunamadı: {json_path}")
        return None

    # CSV'yi oku
    print(f"\n📂 CSV okunuyor...")
    df = pd.read_csv(csv_path)
    print(f"   ✅ {len(df)} satır yüklendi")

    # Matcher'ı başlat
    matcher = PlayerMatcher(str(json_path))

    # Eşleştirme yap
    print("\n🔍 Player eşleştirme yapılıyor...")

    results = []
    for idx, row in df.iterrows():
        bet_player_name = row.get('player_name')

        if pd.isna(bet_player_name):
            continue

        # Eşleştir
        player_id, match_method = matcher.match_player(bet_player_name)

        results.append({
            'bet_player_name': bet_player_name,
            'player_id': player_id,
            'match_method': match_method if match_method else 'NOT_FOUND',
            'game_date': row.get('game_date'),
            'prop_type': row.get('prop_type'),
            'line': row.get('line'),
            'away_team': row.get('away_team'),
            'home_team': row.get('home_team')
        })

    # DataFrame oluştur
    results_df = pd.DataFrame(results)

    # İstatistikler
    print("\n" + "=" * 80)
    print("📊 EŞLEŞTİRME İSTATİSTİKLERİ")
    print("=" * 80)

    total = len(results_df)
    exact_count = len(results_df[results_df['match_method'] == 'EXACT'])
    normalized_count = len(results_df[results_df['match_method'] == 'NORMALIZED'])
    strict_count = len(results_df[results_df['match_method'] == 'STRICT'])
    suffix_count = len(results_df[results_df['match_method'] == 'SUFFIX_REMOVED'])
    nickname_count = len(results_df[results_df['match_method'] == 'NICKNAME'])
    not_found_count = len(results_df[results_df['match_method'] == 'NOT_FOUND'])

    print(f"\n📈 Toplam prop sayısı: {total}")
    print(f"   ✅ EXACT match: {exact_count} ({exact_count/total*100:.1f}%)")
    print(f"   ✅ NORMALIZED match: {normalized_count} ({normalized_count/total*100:.1f}%)")
    print(f"   ✅ STRICT match: {strict_count} ({strict_count/total*100:.1f}%)")
    print(f"   ✅ SUFFIX_REMOVED match: {suffix_count} ({suffix_count/total*100:.1f}%)")
    print(f"   ✅ NICKNAME match: {nickname_count} ({nickname_count/total*100:.1f}%)")
    print(f"   ❌ NOT FOUND: {not_found_count} ({not_found_count/total*100:.1f}%)")

    # Unique player sayısı
    unique_players = results_df['bet_player_name'].nunique()
    found_players = results_df[results_df['player_id'].notna()]['bet_player_name'].nunique()
    not_found_players = results_df[results_df['player_id'].isna()]['bet_player_name'].nunique()

    print(f"\n👥 Unique player sayısı: {unique_players}")
    print(f"   ✅ Bulunan: {found_players}")
    print(f"   ❌ Bulunamayan: {not_found_players}")

    # Bulunamayan oyuncular
    if not_found_count > 0:
        print("\n" + "=" * 80)
        print("❌ BULUNAMAYAN OYUNCULAR")
        print("=" * 80)

        not_found_players_df = results_df[
            results_df['match_method'] == 'NOT_FOUND'
        ][['bet_player_name']].drop_duplicates().sort_values('bet_player_name')

        print(f"\n{len(not_found_players_df)} unique oyuncu bulunamadı:\n")
        for idx, row in not_found_players_df.iterrows():
            print(f"   • {row['bet_player_name']}")

    # CSV'ye kaydet
    print(f"\n💾 Sonuçlar kaydediliyor: {output_csv}")
    results_df.to_csv(output_csv, index=False, encoding='utf-8')
    print(f"   ✅ Kayıt tamamlandı")

    # Match method'a göre grupla ve kaydet
    summary_csv = output_csv.parent / 'player_matching_test_summary.csv'
    summary_df = results_df.groupby('match_method').agg({
        'bet_player_name': 'count'
    }).reset_index()
    summary_df.columns = ['match_method', 'count']
    summary_df['percentage'] = (summary_df['count'] / total * 100).round(2)
    summary_df.to_csv(summary_csv, index=False)
    print(f"   ✅ Özet kaydedildi: {summary_csv}")

    # NOT_FOUND oyuncuları ayrı kaydet
    if not_found_count > 0:
        not_found_csv = output_csv.parent / 'player_matching_test_not_found.csv'
        not_found_df = results_df[results_df['match_method'] == 'NOT_FOUND']
        not_found_df.to_csv(not_found_csv, index=False, encoding='utf-8')
        print(f"   ✅ Bulunamayanlar kaydedildi: {not_found_csv}")

    print("\n" + "=" * 80)
    print("✅ TEST TAMAMLANDI!")
    print("=" * 80)
    print(f"\n📄 Dosyalar:")
    print(f"   • Ana sonuçlar: {output_csv}")
    print(f"   • Özet: {summary_csv}")
    if not_found_count > 0:
        print(f"   • Bulunamayanlar: {not_found_csv}")
    print()

    return results_df


def show_example_normalizations():
    """Örnek normalizasyon göster"""
    print("\n" + "=" * 80)
    print("📝 ÖRNEK NORMALİZASYONLAR")
    print("=" * 80)

    examples = [
        ("Luka Dončić", "Özel karakter"),
        ("A.J. Green", "Noktalı isim"),
        ("Derrick Jones", "Jr eksik"),
        ("Jimmy Butler", "III eksik"),
        ("Isaiah Stewart II", "Roman rakam"),
        ("Nicolas Claxton", "Nickname (Nic)"),
        ("Herbert Jones", "Nickname (Herb)"),
        ("Ron Holland", "Nickname + suffix (Ronald Holland II)"),
    ]

    print("\n{:<25} {:<25} {:<20} {:<20}".format("ORIGINAL", "NORMALIZED", "STRICT", "SUFFIX_RM"))
    print("-" * 90)

    for name, desc in examples:
        normalized = NameNormalizer.remove_accents(name)
        strict = NameNormalizer.strict_normalize(name)
        suffix_rm = NameNormalizer.remove_suffix(name)
        suffix_rm_strict = NameNormalizer.strict_normalize(suffix_rm)
        print(f"{name:<25} {normalized:<25} {strict:<20} {suffix_rm_strict:<20}")

    print("\n📝 Nickname Varyantları (Suffix Removed):")
    print("-" * 80)
    nickname_examples = ["Nicolas Claxton", "Herbert Jones", "Ronald Holland II", "Carlton Carrington"]
    for name in nickname_examples:
        # Önce suffix kaldır
        suffix_removed = NameNormalizer.remove_suffix(name)
        # Sonra varyantlar oluştur
        variants = NameNormalizer.get_nickname_variants(suffix_removed)
        print(f"{name:<25} → suffix_rm: {suffix_removed:<20} → {variants}")

    print()


if __name__ == "__main__":
    # Örnek normalizasyonları göster
    show_example_normalizations()

    # Test'i çalıştır
    results_df = test_player_matching()

    if results_df is not None:
        # İlk 20 satırı göster
        print("\n" + "=" * 80)
        print("📋 İLK 20 SATIR (Önizleme)")
        print("=" * 80)
        print()
        print(results_df.head(20).to_string(index=False))
        print("\n... (devamı CSV dosyasında)")