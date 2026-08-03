import discord
from infrastructure.embeds import PremiumEmbed

class PerformanceEmbed(PremiumEmbed):
    @classmethod
    def create(cls, cache_stats: dict, db_latency: float, task_health: list, perf_data: list):
        embed = cls.analytics("🚀 Production Performance Dashboard", "Enterprise-grade infrastructure metrics.")
        
        # Cache Panel
        cache_str = (
            f"Hits: {cache_stats['hits']}\n"
            f"Misses: {cache_stats['misses']}\n"
            f"Hit Ratio: {cache_stats['hit_ratio']}%\n"
            f"Usage: {cache_stats['size']}/{cache_stats['capacity']}"
        )
        embed.add_field(name="LRU Cache Metrics", value=cache_str, inline=True)
        
        # DB Panel
        embed.add_field(name="Database Metrics", value=f"WAL Mode: Enabled\nForeign Keys: ON\nSync: NORMAL\nPing: {db_latency:.2f}ms", inline=True)
        
        # Task Panel
        active_tasks = sum(1 for t in task_health if t[1] == 'running')
        error_tasks = sum(1 for t in task_health if t[1] == 'error')
        embed.add_field(name="Task Supervisor", value=f"Active: {active_tasks}\nErrors: {error_tasks}\nTotal Monitored: {len(task_health)}", inline=True)
        
        return embed

class TaskMonitorEmbed(PremiumEmbed):
    @classmethod
    def create(cls, task_health: list):
        embed = cls.info("⚙️ Supervisor Task Monitor", "Live state of background schedulers.")
        
        if not task_health:
            embed.add_field(name="Status", value="No supervised tasks registered.", inline=False)
            return embed
            
        for t in task_health:
            name, status, hb, restarts, success, failure, reason = t
            emoji = "✅" if status in ("running", "success") else "❌" if status == "error" else "⏸️"
            val = f"Status: {status}\nRestarts: {restarts}"
            if status == "error" and reason:
                val += f"\nReason: {reason[:100]}"
            embed.add_field(name=f"{emoji} {name}", value=val, inline=True)
            
        return embed

