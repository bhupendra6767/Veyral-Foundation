import asyncio
import sys
import traceback
from core.config import ConfigManager
from core.bot import VeyraBot
from core.logger import LoggerSystem

async def main():
    try:
        config = ConfigManager()
    except EnvironmentError as e:
        print(f"[FATAL] Configuration error: {e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"[FATAL] Failed to load configuration: {e}", file=sys.stderr)
        sys.exit(1)

    bot = VeyraBot(config)
    
    try:
        await bot.start(config.discord_token)
    except KeyboardInterrupt:
        pass
    except Exception as e:
        log = LoggerSystem.get_logger("errors")
        log.exception(f"Unhandled bot exception: {e}")
        traceback.print_exc()
    finally:
        if not bot.is_closed():
            await bot.close()

if __name__ == "__main__":
    asyncio.run(main())
