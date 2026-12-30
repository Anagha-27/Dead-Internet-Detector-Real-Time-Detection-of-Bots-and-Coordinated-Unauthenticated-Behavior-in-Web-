# Background script for Dead Internet Detector extension

// Listen for messages from content scripts
chrome.runtime.onMessage.addListener((request, sender, sendResponse) => {
  if (request.type === 'checkStatus') {
    // Perform fetch to backend
    fetch('http://127.0.0.1:8000/v1/ping')
      .then(res => res.json())
      .then(data => {
        // Assume data.message contains status like 'pong' or actual platform info
        const badgeText = data.message === 'pong' ? 'OK' : 'ERR';
        chrome.action.setBadgeText({text: badgeText});
        chrome.action.setBadgeBackgroundColor({color: badgeText === 'OK' ? '#0F0' : '#F00'});
        sendResponse({status: 'done', info: data});
      })
      .catch(err => {
        chrome.action.setBadgeText({text: '✖'});
        chrome.action.setBadgeBackgroundColor({color: '#F00'});
        sendResponse({status: 'error', error: err.toString()});
      });
    // Return true to indicate async response
    return true;
  }
});
