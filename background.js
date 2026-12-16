// Background for Mark and Copy: routes popup clicks, starts the native host
// for the screen copy, opens the marker window, and copies the picture when
// that window closes.
//
// It runs as a page in Firefox and as a service worker in Chromium
// (manifest "background" lists both; Firefox 121+ uses scripts, Chrome 121+
// ignores them; MDN background docs, checked 2026-12-16). A service worker
// has no window and no navigator.clipboard, and Chromium may stop it while
// the marker window sits open. So:
// - timers use the global setTimeout, not window.setTimeout;
// - what must outlive a stop is kept in storage.session (see saved below);
// - the copy on close falls back to the native host (wl-copy on Wayland).

const SAVED_KEY = "mark-and-copy-state";
const PIECE = 400000;

// Only true while the native host is open for a selection. A restarted
// worker has no host open, so false is the right start.
let selecting = false;
let selectTool = "";
let selectStatus = "Click one corner.";

// INVARIANT: every field here is written back with save() after it changes.
// Without that, a stopped worker forgets the marker window and the close
// copy is lost.
let saved = null;
let loading = null;

function load() {
  if (saved) {
    return Promise.resolve(saved);
  }
  if (!loading) {
    loading = browser.storage.session.get(SAVED_KEY).then((stored) => {
      saved = Object.assign({
        markerWindowId: null,
        idleStatus: "Click a tool.",
        stagedUrl: null,
        alreadyCopied: false,
        stageGeneration: 0
      }, stored[SAVED_KEY] || {});
      return saved;
    });
  }
  return loading;
}

function save() {
  return browser.storage.session.set({ [SAVED_KEY]: saved }).catch(() => {});
}

browser.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (!message || typeof message.type !== "string") {
    return false;
  }
  if (message.type === "status") {
    setChrome(message.text || "", message.badge || "");
    sendResponse({ ok: true });
    return false;
  }
  if (message.type === "ready") {
    selecting = false;
    sendResponse({ ok: true });
    return false;
  }
  if (message.type === "writeClipboard") {
    copyPng(message.dataUrl).then(() => {
      sendResponse({ ok: true });
    }, (error) => {
      sendResponse({ ok: false, error: String(error) });
    });
    return true;
  }
  if (message.type === "stage") {
    load().then(() => {
      if (typeof message.dataUrl === "string" && message.dataUrl.indexOf("data:image/png") === 0) {
        saved.stagedUrl = message.dataUrl;
        return save();
      }
      return undefined;
    }).then(() => sendResponse({ ok: true }));
    return true;
  }
  if (message.type === "copied") {
    load().then(() => {
      saved.alreadyCopied = true;
      return save();
    }).then(() => sendResponse({ ok: true }));
    return true;
  }
  if (message.type === "getState") {
    if (selecting) {
      sendResponse(selectState());
      return false;
    }
    route(message).then(sendResponse, () => sendResponse(idleState()));
    return true;
  }
  if (message.type === "start") {
    const tool = message.tool === "bingo" ? "bingo" : "highlighter";
    if (selecting) {
      sendResponse(selectState());
      return false;
    }
    markerTabId().then((tabId) => {
      if (tabId !== null) {
        return browser.tabs.sendMessage(tabId, message).then(sendResponse, () => sendResponse(idleState()));
      }
      sendResponse({
        ok: true,
        tool: tool,
        count: 0,
        status: "Click one corner."
      });
      setTimeout(() => {
        beginSelect(tool);
      }, 80);
    });
    return true;
  }
  if (message.type === "score") {
    route(message).then(sendResponse, (error) => {
      sendResponse({ ok: false, error: String(error), status: idleState().status });
    });
    return true;
  }
  return false;
});

browser.windows.onRemoved.addListener((windowId) => {
  load().then(() => {
    if (windowId !== saved.markerWindowId) {
      return;
    }
    saved.markerWindowId = null;
    selecting = false;
    save();
    const generation = saved.stageGeneration;
    const unmarked = browser.storage.session.get("mark-and-copy-picture").then((stored) => {
      return browser.storage.session.remove([
        "mark-and-copy-picture",
        "mark-and-copy-tool"
      ]).then(() => stored["mark-and-copy-picture"] || null);
    }, () => null);
    // Wait for the closing page's last "stage" message to land.
    setTimeout(() => unmarked.then((picture) => {
      if (generation !== saved.stageGeneration) {
        return;
      }
      // A window closed before its page loaded has staged nothing yet.
      const url = saved.stagedUrl || picture;
      const skip = saved.alreadyCopied;
      saved.stagedUrl = null;
      saved.alreadyCopied = false;
      if (skip) {
        idle("Copied.");
        return;
      }
      if (!url) {
        saved.idleStatus = "Click a tool.";
        save();
        setChrome("", "");
        return;
      }
      save();
      copyPng(url).then(() => {
        if (generation === saved.stageGeneration) {
          idle("Copied.");
        }
      }, () => {
        if (generation === saved.stageGeneration) {
          idle("Copy did not work.");
        }
      });
    }), 80);
  });
});

function idle(text) {
  saved.idleStatus = text;
  save();
  setChrome(text, "");
}

function selectState() {
  return {
    tool: selectTool,
    count: 0,
    status: selectStatus
  };
}

function idleState() {
  return {
    tool: "",
    count: 0,
    status: saved ? saved.idleStatus : "Click a tool."
  };
}

function setChrome(text, badge) {
  const title = text ? "Mark and Copy. " + text : "Mark and Copy";
  browser.action.setTitle({ title: title });
  browser.action.setBadgeText({ text: badge || "" });
  browser.action.setBadgeBackgroundColor({ color: "#1a1a1a" });
  if (browser.action.setBadgeTextColor) {
    browser.action.setBadgeTextColor({ color: "#ffffff" });
  }
}

function markerTabId() {
  return load().then(() => {
    if (saved.markerWindowId === null) {
      return null;
    }
    return browser.windows.get(saved.markerWindowId, { populate: true }).then((win) => {
      const tab = win.tabs && win.tabs[0];
      if (!tab) {
        saved.markerWindowId = null;
        save();
        return null;
      }
      return tab.id;
    }, () => {
      saved.markerWindowId = null;
      save();
      return null;
    });
  });
}

function route(message) {
  return markerTabId().then((tabId) => {
    if (tabId === null) {
      return idleState();
    }
    return browser.tabs.sendMessage(tabId, message);
  });
}

function copyPng(dataUrl) {
  // Firefox's background page has navigator.clipboard. A Chromium service
  // worker does not, so it asks the native host (wl-copy on Wayland).
  const canWrite = typeof navigator !== "undefined" && navigator.clipboard &&
    typeof ClipboardItem !== "undefined";
  if (!canWrite) {
    return hostCopy(dataUrl);
  }
  return fetch(dataUrl).then((response) => response.blob()).then((blob) => {
    return navigator.clipboard.write([
      new ClipboardItem({ "image/png": blob })
    ]);
  }).catch(() => hostCopy(dataUrl));
}

function hostCopy(dataUrl) {
  const comma = dataUrl.indexOf(",");
  const encoded = comma === -1 ? "" : dataUrl.slice(comma + 1);
  const parts = [];
  for (let i = 0; i < encoded.length; i += PIECE) {
    parts.push(encoded.slice(i, i + PIECE));
  }
  if (parts.length === 0) {
    return Promise.reject(new Error("no picture"));
  }
  return new Promise((resolve, reject) => {
    let settled = false;
    const port = browser.runtime.connectNative("mark_and_copy");
    const finish = (fn) => {
      if (settled) {
        return;
      }
      settled = true;
      try {
        port.disconnect();
      } catch (error) {
        // The host is already gone.
      }
      fn();
    };
    port.onMessage.addListener((msg) => {
      if (msg && msg.ok === true && msg.event === "piece") {
        return;
      }
      if (msg && msg.ok === true && msg.event === "copied") {
        finish(resolve);
        return;
      }
      finish(() => reject(new Error((msg && msg.error) || "copy failed")));
    });
    port.onDisconnect.addListener(() => {
      finish(() => reject(new Error("host disconnected")));
    });
    parts.forEach((data, index) => {
      port.postMessage({ cmd: "copy", index: index, count: parts.length, data: data });
    });
  });
}

function beginSelect(tool) {
  selecting = true;
  selectTool = tool;
  selectStatus = "Click one corner.";
  setChrome(selectStatus, "");
  load().then(() => {
    saved.idleStatus = "Click a tool.";
    saved.stageGeneration += 1;
    saved.stagedUrl = null;
    saved.alreadyCopied = false;
    save();
    return selectPng((text) => {
      selectStatus = text;
      setChrome(text, "");
    });
  }).then((png) => {
    // The picture is stored once, under its own key. The marker page stages
    // the marked copy as soon as it loads.
    const dataUrl = "data:image/png;base64," + png;
    return browser.storage.session.set({
      "mark-and-copy-picture": dataUrl,
      "mark-and-copy-tool": tool
    }).then(() => browser.windows.create({
      url: browser.runtime.getURL("marker.html"),
      type: "popup",
      width: 640,
      height: 480,
      focused: true
    }));
  }).then((created) => {
    saved.markerWindowId = created.id;
    save();
    setTimeout(() => {
      selecting = false;
    }, 8000);
  }).catch((error) => {
    const reason = String(error);
    if (reason.indexOf("cancel") !== -1) {
      saved.idleStatus = "Click a tool.";
      save();
      setChrome("", "");
    } else {
      idle("The picture did not copy.");
    }
    selecting = false;
  });
}

function selectPng(onStatus) {
  return new Promise((resolve, reject) => {
    let settled = false;
    const parts = [];
    const port = browser.runtime.connectNative("mark_and_copy");
    const finish = (fn) => {
      if (settled) {
        return;
      }
      settled = true;
      clearTimeout(timer);
      try {
        port.disconnect();
      } catch (error) {
        // The host is already gone.
      }
      fn();
    };
    const timer = setTimeout(() => {
      finish(() => reject(new Error("timed out")));
    }, 600000);
    port.onMessage.addListener((msg) => {
      if (msg && msg.event === "status" && typeof msg.text === "string") {
        onStatus(msg.text);
        return;
      }
      if (!msg || msg.ok !== true || typeof msg.data !== "string") {
        finish(() => reject(new Error((msg && msg.error) || "capture failed")));
        return;
      }
      parts[msg.index] = msg.data;
      const got = parts.filter((part) => typeof part === "string").length;
      if (got === msg.count) {
        finish(() => resolve(parts.join("")));
      }
    });
    port.onDisconnect.addListener(() => {
      const reason = browser.runtime.lastError;
      setTimeout(() => {
        finish(() => reject(new Error(reason ? reason.message : "host disconnected")));
      }, 50);
    });
    port.postMessage({ cmd: "select" });
  });
}
