import os
from pathlib import Path
from dotenv import load_dotenv

# Load .env file
load_dotenv()

class Config:
    # ========================================================================
    # 🌍 GLOBAL SETTINGS
    # ========================================================================
    BASE_DIR = Path(__file__).resolve().parent
    
    # 🗄️ SUPABASE
    SUPABASE_URL = os.getenv("SUPABASE_URL")
    SUPABASE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY")
    
    # Tables
    TABLE_GAMES = 'nba_games'
    TABLE_PLAYER_LOGS = 'player_game_logs'
    TABLE_PLAYER_PROPS = 'nba_player_props'
    TABLE_TEAM_PROFILES = 'nba_team_profiles'
    TABLE_TEAM_OPP_PROFILES = 'nba_team_opp_profiles'

    # 🔑 EXTERNAL APIs
    THE_ODDS_API_KEY = os.getenv("THE_ODDS_API_KEY") # For Odds Scraper

    # ========================================================================
    # 📁 PATHS
    # ========================================================================
    # Dirs
    DIR_PLAYER_STATS = BASE_DIR / 'player_stats'
    DIR_BETTING_DATA = BASE_DIR / 'betting_data'
    DIR_TEAM_PROFILE = BASE_DIR / 'team_profile_data'

    # Files - Player Stats
    FILE_GAMES_JSON = DIR_PLAYER_STATS / 'nba_games.json'
    FILE_PLAYER_LOGS_JSON = DIR_PLAYER_STATS / 'nba_player_game_logs.json'
    
    # Files - Betting Data
    FILE_PROPS_CSV = DIR_BETTING_DATA / 'nba_player_props_fanduel.csv'
    FILE_PROPS_JSON = DIR_BETTING_DATA / 'nba_player_props.json'
    
    # Files - Team Profile
    FILE_TEAM_PROFILES_JSON = DIR_TEAM_PROFILE / 'nba_team_profiles.json'
    FILE_TEAM_OPP_PROFILES_JSON = DIR_TEAM_PROFILE / 'nba_team_opp_profiles.json'

    # ========================================================================
    # ⚙️ SCRAPING SETTINGS
    # ========================================================================
    HEADLESS_MODE = True
    
    # 🏀 Player Stats Scraper
    GAMES_START_DATE = '2025-10-21'
    GAMES_DAYS_FORWARD = 4
    GAMES_INCREMENTAL_MODE = True
    GAMES_PAGE_LOAD_WAIT = 5
    GAMES_SCROLL_WAIT = 2
    GAMES_RATE_LIMIT_SLEEP = 2

    # 📊 Player Logs Scraper
    LOGS_MODE = 1 # 0: Full, 1: Incremental, 2: Incr+Update
    LOGS_RECHECK_LAST_N_DAYS = 8
    LOGS_PAGE_LOAD_WAIT = 10
    LOGS_RATE_LIMIT_SLEEP = 3
    LOGS_RANDOM_SLEEP_MIN = 2
    LOGS_RANDOM_SLEEP_MAX = 5
    LOGS_RESTART_BROWSER_EVERY_N_GAMES = 20
    LOGS_ONLY_FINISHED_GAMES = True
    
    # 🎲 Betting Data Scraper
    ODDS_API_BASE_URL = "https://api.the-odds-api.com/v4"
    
    # ========================================================================
    # 🚀 PIPELINE CONTROL
    # ========================================================================
    # General
    UPLOAD_TO_SUPABASE = True
    UPLOAD_BATCH_SIZE = 1000
    
    # Player Stats - Logic Flags
    RUN_GAMES_SCRAPER = True
    RUN_LOGS_SCRAPER = True
    STATS_UPLOAD_MODE = "upsert" # skip, upsert, replace
    
    # Betting Data - Logic Flags
    RUN_ODDS_SCRAPER = True
    RUN_BETTING_PROCESSOR = True
    BETTING_PROCESSOR_MODE = 'incremental' # incremental, full
    BETTING_UPLOAD_MODE = 'incremental' # incremental, full, replace
    BETTING_CHECK_DAYS = 9

    # Team Profile - Logic Flags
    RUN_TEAM_SCRAPERS = True
    
    @classmethod
    def validate(cls):
        """Validate critical configuration"""
        if not cls.SUPABASE_URL:
            raise ValueError("❌ SUPABASE_URL environment variable is missing!")
        if not cls.SUPABASE_KEY:
            raise ValueError("❌ SUPABASE_SERVICE_ROLE_KEY environment variable is missing!")
            
