# Execution lock

The bot may place orders ONLY when the line below says `claude`.
Anything else (none, me, blank, file missing) = no new orders.

Change the word to turn trading on or off. It takes effect on the next loop cycle.
Set it to `none` any time you are editing the bot, changing rules, or not watching.

active_owner: none
