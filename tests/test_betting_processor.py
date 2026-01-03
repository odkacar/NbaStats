import sys
import pytest
from pathlib import Path
from unittest.mock import MagicMock, patch

# Add root directory to path
sys.path.append(str(Path(__file__).resolve().parent.parent))

from betting_data.betting_processor import NameNormalizer, BettingDataProcessor

class TestNameNormalizer:
    
    def test_remove_accents(self):
        assert NameNormalizer.remove_accents("Luka Dončić") == "Luka Doncic"
        assert NameNormalizer.remove_accents("Dāvis Bertāns") == "Davis Bertans"
        assert NameNormalizer.remove_accents("Nikola Jokić") == "Nikola Jokic"
        
    def test_strict_normalize(self):
        assert NameNormalizer.strict_normalize("A.J. Green") == "ajgreen"
        assert NameNormalizer.strict_normalize("Luka Doncic") == "lukadoncic"
        assert NameNormalizer.strict_normalize("  Space  ") == "space"
        
    def test_remove_suffix(self):
        assert NameNormalizer.remove_suffix("Derrick Jones Jr.") == "Derrick Jones"
        assert NameNormalizer.remove_suffix("Jimmy Butler III") == "Jimmy Butler"
        assert NameNormalizer.remove_suffix("John Doe Sr.") == "John Doe"
        assert NameNormalizer.remove_suffix("Simple Name") == "Simple Name"
        
    def test_get_nickname_variants(self):
        variants = NameNormalizer.get_nickname_variants("Nicolas Claxton")
        assert "Nicolas Claxton" in variants
        assert "Nic Claxton" in variants
        
        variants = NameNormalizer.get_nickname_variants("Herbert Jones")
        assert "Herb Jones" in variants

class TestBettingDataProcessor:
    
    @pytest.fixture
    def processor(self):
        # Initialize without loading files
        with patch.object(BettingDataProcessor, '_load_games', return_value={}), \
             patch.object(BettingDataProcessor, '_load_players', return_value=None):
            proc = BettingDataProcessor(nba_games_json_path='dummy', player_logs_json_path='dummy')
            
            # Manually populate lookups for testing
            proc.player_lookup = {'LeBron James': '001', 'Luka Doncic': '002'}
            proc.normalized_lookup = {'lukadoncic': '002'} # Using strict key logic simulation or just normalized logic
            # Note: The code uses: normalized_name = remove_accents(name) -> 'Luka Doncic'
            # strict_lookup uses strict_normalize -> 'lukadoncic'
            
            proc.normalized_lookup = {'Luka Doncic': '002'}
            proc.strict_lookup = {'lukadoncic': '002', 'ajgreen': '003'}
            proc.suffix_removed_lookup = {'derrickjones': '004'}
            proc.nickname_lookup = {'nicclaxton': '005'}
            
            return proc

    def test_match_player_id_exact(self, processor):
        assert processor.match_player_id('LeBron James') == '001'
        
    def test_match_player_id_normalized(self, processor):
        assert processor.match_player_id('Luka Dončić') == '002'
        
    def test_match_player_id_strict(self, processor):
        assert processor.match_player_id('A.J. Green') == '003'
        
    def test_match_player_id_suffix(self, processor):
        # Suffix logic: remove_suffix -> strict_normalize -> lookup
        # "Derrick Jones Jr." -> "Derrick Jones" -> "derrickjones" -> '004'
        assert processor.match_player_id('Derrick Jones Jr.') == '004'
        
    def test_match_player_id_nickname(self, processor):
        # Nickname logic: "Nicolas Claxton" -> "Nic Claxton" -> "nicclaxton" -> '005'
        assert processor.match_player_id('Nicolas Claxton') == '005'

    def test_match_player_id_not_found(self, processor):
        assert processor.match_player_id('Unknown Player') is None
