// Theme Mania field colours.
//
// Adds fields.css to every page and frame as a USER style sheet. A user style sheet sits below everything a site
// writes itself, whatever form the site's rules take (cascade layers, :where(), low-weight selectors), and above
// the browser's built-in defaults: exactly the place for replacement defaults.
//
// Version 1.0 listed the file under "content_scripts", which adds it as an AUTHOR sheet. Sites that keep their own
// rules in cascade layers (@layer) then lost to it, because un-layered author rules beat layered ones: white text on
// white buttons on such sites. Nothing is read from the page and nothing else is changed.

const SHEET = { files: ["fields.css"], origin: "USER" };

function add(tabId, frameId) {
  chrome.scripting.insertCSS({ target: { tabId, frameIds: [frameId] }, ...SHEET }).catch(() => {
    // pages a browser never lets add-ons touch (its own settings pages, the add-on store): nothing to do
  });
}

// every new document, in every frame, as soon as the browser commits to it
chrome.webNavigation.onCommitted.addListener((d) => add(d.tabId, d.frameId));

// pages already open when the add-on is installed, updated or switched on
async function addToOpenPages() {
  for (const tab of await chrome.tabs.query({})) {
    if (tab.id === undefined) continue;
    chrome.scripting.insertCSS({ target: { tabId: tab.id, allFrames: true }, ...SHEET }).catch(() => {});
  }
}
chrome.runtime.onInstalled.addListener(addToOpenPages);
chrome.runtime.onStartup.addListener(addToOpenPages);
