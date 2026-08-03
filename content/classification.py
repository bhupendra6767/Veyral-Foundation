import re

class ClassificationEngine:
    """Automatically classifies Minecraft content based on title, url, and source."""
    
    @staticmethod
    def classify(title: str, url: str, source_type: str) -> str:
        """Determines the category of the content."""
        title_lower = title.lower()
        url_lower = url.lower()
        
        # Exact matching patterns
        if "snapshot" in title_lower or "pre-release" in title_lower or "release candidate" in title_lower:
            return "Snapshot"
            
        if "minecraft java edition" in title_lower and "release" in title_lower:
            return "Release"
            
        if "security" in title_lower and ("alert" in title_lower or "vulnerability" in title_lower):
            return "Security"
            
        if source_type.lower() == "modrinth" or source_type.lower() == "curseforge":
            if "plugin" in title_lower:
                return "Plugin"
            elif "datapack" in title_lower:
                return "Datapack"
            elif "resourcepack" in title_lower or "resource pack" in title_lower:
                return "Resource Pack"
            return "Mod"
            
        if "spigot" in url_lower or "papermc" in url_lower or "purpur" in url_lower:
            return "Server Software"
            
        if "github.com" in url_lower and "releases" in url_lower:
            return "GitHub Release"
            
        if "youtube.com" in url_lower or "youtu.be" in url_lower:
            return "Video"
            
        return "News"
