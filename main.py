import sys
import argparse
import logging
from pathlib import Path

# Logging setup
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Import Config
from config import Config

# Import Pipelines
# Note: We import inside main or try/except to handle potential import errors gracefully
try:
    from player_stats.stats_main import NbaPipeline
    from betting_data.main_props import PropsPipeline
    from team_profile_data.team_profile_main import TeamProfilePipeline
except ImportError as e:
    logger.error(f"❌ Import Error: {e}")
    logger.error("Make sure you are running from the root directory.")
    sys.exit(1)

def main():
    parser = argparse.ArgumentParser(description="NBA Stats Pipeline Orchestrator")
    
    # Sub-pipeline controls
    parser.add_argument('--skip-stats', action='store_true', help="Skip Player Stats Pipeline")
    parser.add_argument('--skip-betting', action='store_true', help="Skip Betting Data Pipeline")
    parser.add_argument('--skip-teams', action='store_true', help="Skip Team Profile Pipeline")
    
    # Global overrides passed to Config
    parser.add_argument('--skip-scrape', action='store_true', help="Disable all scrapers globally")
    parser.add_argument('--skip-upload', action='store_true', help="Disable all uploads globally")
    parser.add_argument('--headless', action='store_true', help="Force headless mode for all scrapers")

    args = parser.parse_args()

    # Apply global config overrides
    if args.skip_scrape:
        logger.info("⚠️  Global Skip Scrape Enabled")
        Config.RUN_GAMES_SCRAPER = False
        Config.RUN_LOGS_SCRAPER = False
        Config.RUN_ODDS_SCRAPER = False
        Config.RUN_TEAM_SCRAPERS = False
    
    if args.skip_upload:
        logger.info("⚠️  Global Skip Upload Enabled")
        Config.UPLOAD_TO_SUPABASE = False
        
    if args.headless:
        logger.info("⚠️  Force Headless Mode Enabled")
        Config.HEADLESS_MODE = True

    logger.info("\n" + "="*80)
    logger.info("🚀 STARTING MASTER PIPELINE")
    logger.info("="*80)
    
    success_stats = True
    success_betting = True
    success_teams = True

    # 1. Player Stats Pipeline
    if not args.skip_stats:
        logger.info("\n" + "-"*40)
        logger.info("🏀 RUNNING PLAYER STATS PIPELINE...")
        logger.info("-"*40)
        try:
            pipeline = NbaPipeline()
            if not pipeline.run():
                success_stats = False
                logger.error("❌ Player Stats Pipeline Failed")
            else:
                logger.info("✅ Player Stats Pipeline Completed")
        except Exception as e:
            logger.error(f"❌ Player Stats Pipeline Error: {e}")
            import traceback
            traceback.print_exc()
            success_stats = False
    else:
        logger.info("\n⏭️  Skipping Player Stats Pipeline")

    # 2. Betting Data Pipeline
    if not args.skip_betting:
        logger.info("\n" + "-"*40)
        logger.info("� RUNNING BETTING DATA PIPELINE...")
        logger.info("-"*40)
        try:
            pipeline = PropsPipeline()
            if not pipeline.run():
                success_betting = False
                logger.error("❌ Betting Pipeline Failed")
            else:
                logger.info("✅ Betting Pipeline Completed")
        except Exception as e:
            logger.error(f"❌ Betting Pipeline Error: {e}")
            import traceback
            traceback.print_exc()
            success_betting = False
    else:
        logger.info("\n⏭️  Skipping Betting Data Pipeline")

    # 3. Team Profile Pipeline
    if not args.skip_teams:
        logger.info("\n" + "-"*40)
        logger.info("🛡️ RUNNING TEAM PROFILE PIPELINE...")
        logger.info("-"*40)
        try:
            pipeline = TeamProfilePipeline()
            if not pipeline.run():
                success_teams = False
                logger.error("❌ Team Profile Pipeline Failed")
            else:
                logger.info("✅ Team Profile Pipeline Completed")
        except Exception as e:
            logger.error(f"❌ Team Profile Pipeline Error: {e}")
            import traceback
            traceback.print_exc()
            success_teams = False
    else:
        logger.info("\n⏭️  Skipping Team Profile Pipeline")

    logger.info("\n" + "="*80)
    logger.info("🏁 MASTER PIPELINE COMPLETE")
    logger.info(f"   Stats Pipeline:   {'✅ Success' if success_stats else '❌ Failed' + (' (Skipped)' if args.skip_stats else '')}")
    logger.info(f"   Betting Pipeline: {'✅ Success' if success_betting else '❌ Failed' + (' (Skipped)' if args.skip_betting else '')}")
    logger.info(f"   Team Pipeline:    {'✅ Success' if success_teams else '❌ Failed' + (' (Skipped)' if args.skip_teams else '')}")
    logger.info("="*80)

    if not (success_stats and success_betting and success_teams):
        sys.exit(1)
    
    sys.exit(0)

if __name__ == "__main__":
    main()