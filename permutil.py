"""Channel permission helpers.

discord.py's set_permissions(target, **flags) REPLACES the whole overwrite,
so changing one flag (e.g. send_messages for a lock) silently wipes others
(e.g. view_channel=False that hides a staff channel). These helpers read the
existing overwrite, change only the requested flags, and delete it when empty.
"""


async def set_flags(channel, target, **flags):
    overwrite = channel.overwrites_for(target)
    for name, value in flags.items():
        setattr(overwrite, name, value)
    if overwrite.is_empty():
        await channel.set_permissions(target, overwrite=None)
    else:
        await channel.set_permissions(target, overwrite=overwrite)
