// mail-E: clicking the toolbar icon opens the side panel; MV3 gives no other way in.
chrome.sidePanel
  .setPanelBehavior({ openPanelOnActionClick: true })
  .catch((err) => console.error('sidePanel.setPanelBehavior:', err))
