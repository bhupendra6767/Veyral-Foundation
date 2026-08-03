import discord
import datetime

class PremiumEmbed(discord.Embed):
    """Reusable Premium Embed system ensuring consistent branding and layout."""
    
    BRAND_COLOR = 0x5865F2 # Primary brand color (blurple)
    ERROR_COLOR = 0xED4245
    SUCCESS_COLOR = 0x57F287
    WARN_COLOR = 0xFEE75C

    def __init__(self, title: str, description: str, color: int = BRAND_COLOR, **kwargs):
        # Remove timestamp from kwargs if provided — we always set it internally.
        kwargs.pop('timestamp', None)
        super().__init__(
            title=title,
            description=description,
            color=color,
            timestamp=datetime.datetime.now(datetime.timezone.utc),
            **kwargs
        )
        self.set_footer(text="Veyra Enterprise", icon_url="https://cdn.discordapp.com/embed/avatars/0.png")

    @classmethod
    def success(cls, title: str, description: str):
        return cls(title=title, description=description, color=cls.SUCCESS_COLOR)
        
    @classmethod
    def error(cls, title: str, description: str):
        return cls(title=title, description=description, color=cls.ERROR_COLOR)
        
    @classmethod
    def warning(cls, title: str, description: str):
        return cls(title=title, description=description, color=cls.WARN_COLOR)

    @classmethod
    def info(cls, title: str, description: str):
        return cls(title=title, description=description, color=cls.BRAND_COLOR)

    @classmethod
    def security(cls, title: str, description: str):
        return cls(title=title, description=description, color=0x2B2D31) # Dark theme for security

    @classmethod
    def analytics(cls, title: str, description: str):
        return cls(title=title, description=description, color=0x3498DB) # Blue theme for analytics

