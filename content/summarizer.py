from infrastructure.embeds import PremiumEmbed

class ContentSummarizer:
    """Cleans titles, trims descriptions, and generates Discord embeds."""
    
    @staticmethod
    def create_embed(title: str, description: str, url: str, category: str, source_name: str) -> PremiumEmbed:
        # Clean title
        if len(title) > 250:
            title = title[:247] + "..."
            
        # Clean description
        # We strip some basic HTML tags if they exist (naive approach for this foundation)
        clean_desc = description.replace("<p>", "").replace("</p>", "\n").replace("<br>", "\n")
        
        # Trim description
        if len(clean_desc) > 1000:
            clean_desc = clean_desc[:997] + "..."
            
        embed = PremiumEmbed.info(
            title=title,
            description=clean_desc
        )
        embed.url = url
        embed.add_field(name="Category", value=category, inline=True)
        embed.add_field(name="Source", value=source_name, inline=True)
        
        return embed
