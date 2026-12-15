"""
Keeps the scheme data honest over time.

- checker: re-downloads each official source, compares it with the saved copy and checks that the key
  figures the rules depend on are still on the page.
- status: turns the rule files' verification records and the latest check into a per-scheme status
  (CURRENT, REVIEW_DUE, EXPIRED, SOURCE_CHANGED) that the bot, the DPR and the website show.
- scheduler: runs the check on a timer inside the app and alerts the maintainer when something changes.
"""
