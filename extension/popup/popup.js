document.addEventListener('DOMContentLoaded', () => {
  const currentPlatformEl = document.getElementById('currentPlatform');
  const sensitivitySlider = document.getElementById('sensitivitySlider');
  const sensitivityVal = document.getElementById('sensitivityVal');
  const btnOptions = document.getElementById('btnOptions');
  const statusPill = document.getElementById('statusPill');

  const countHuman = document.getElementById('countHuman');
  const countAI = document.getElementById('countAI');
  const countSuspicious = document.getElementById('countSuspicious');
  const countBot = document.getElementById('countBot');

  let detectedPlatformKey = null;
  const platformToggleContainer = document.getElementById('platformToggleContainer');
  const platformToggle = document.getElementById('platformToggle');
  const platformToggleLabel = document.getElementById('platformToggleLabel');

  // 1. Health check to update status pill
  fetch('http://127.0.0.1:8000/v1/health')
    .then(r => r.json())
    .then(data => {
      if (statusPill) {
        statusPill.textContent = data.status === 'healthy' ? 'Online' : 'Degraded';
        statusPill.style.backgroundColor = data.status === 'healthy' ? '#10b981' : '#f59e0b';
        statusPill.style.color = '#ffffff';
      }
    })
    .catch(() => {
      if (statusPill) {
        statusPill.textContent = 'Offline';
        statusPill.style.backgroundColor = '#ef4444';
        statusPill.style.color = '#ffffff';
      }
    });

  // 2. Detect active tab platform & query page analysis statistics
  chrome.tabs.query({ active: true, currentWindow: true }, (tabs) => {
    if (tabs && tabs[0] && tabs[0].url) {
      const url = tabs[0].url;
      if (url.includes('youtube.com')) {
        currentPlatformEl.textContent = 'YouTube';
        detectedPlatformKey = 'youtube';
      } else if (url.includes('reddit.com')) {
        currentPlatformEl.textContent = 'Reddit';
        detectedPlatformKey = 'reddit';
      } else if (url.includes('twitter.com') || url.includes('x.com')) {
        currentPlatformEl.textContent = 'X (Twitter)';
        detectedPlatformKey = 'twitter';
      } else if (url.includes('instagram.com')) {
        currentPlatformEl.textContent = 'Instagram';
        detectedPlatformKey = 'instagram';
      } else if (url.includes('flipkart.com')) {
        currentPlatformEl.textContent = 'Flipkart (Shopping Reviews)';
        detectedPlatformKey = 'flipkart';
      } else {
        currentPlatformEl.textContent = 'Global Overview';
      }

      // Query active tab's content script for live on-page counts
      if (tabs[0].id) {
        chrome.tabs.sendMessage(tabs[0].id, { action: 'GET_PAGE_STATS' }, (res) => {
          if (res && res.pageStats) {
            updateCountDisplay(res.pageStats);
          } else {
            // Fallback: Fetch global detection counts from backend
            fetchGlobalStats();
          }
        });
      } else {
        fetchGlobalStats();
      }

      if (detectedPlatformKey && platformToggleContainer && platformToggle) {
        platformToggleContainer.style.display = 'block';
        chrome.runtime.sendMessage({ action: 'GET_SETTINGS' }, (res) => {
          if (res && res.settings && res.settings.enabledPlatforms) {
            const isEnabled = res.settings.enabledPlatforms[detectedPlatformKey] !== false;
            platformToggle.checked = isEnabled;
            platformToggleLabel.textContent = isEnabled ? 'Enabled' : 'Disabled';
          }
        });

        platformToggle.addEventListener('change', () => {
          const isEnabled = platformToggle.checked;
          platformToggleLabel.textContent = isEnabled ? 'Enabled' : 'Disabled';
          chrome.runtime.sendMessage({ action: 'GET_SETTINGS' }, (res) => {
            if (res && res.settings) {
              const updated = {
                ...res.settings,
                enabledPlatforms: {
                  ...res.settings.enabledPlatforms,
                  [detectedPlatformKey]: isEnabled
                }
              };
              chrome.runtime.sendMessage({ action: 'UPDATE_SETTINGS', settings: updated });
            }
          });
        });
      }
    } else {
      fetchGlobalStats();
    }
  });

  function updateCountDisplay(stats) {
    if (countHuman) countHuman.textContent = stats.HUMAN || 0;
    if (countAI) countAI.textContent = stats.AI_GENERATED || 0;
    if (countSuspicious) countSuspicious.textContent = stats.SUSPICIOUS || 0;
    if (countBot) countBot.textContent = stats.BOT_NETWORK || 0;
  }

  function fetchGlobalStats() {
    fetch('http://127.0.0.1:8000/v1/stats')
      .then(r => r.json())
      .then(data => {
        const counts = data.label_counts || data.by_label || {};
        updateCountDisplay(counts);
      })
      .catch(() => {});
  }

  // 3. Load stored sensitivity setting
  chrome.runtime.sendMessage({ action: 'GET_SETTINGS' }, (res) => {
    if (res && res.settings) {
      const sens = Math.round((res.settings.sensitivity || 0.5) * 100);
      sensitivitySlider.value = sens;
      sensitivityVal.textContent = sens + '%';
    }
  });

  // 4. Update sensitivity slider
  sensitivitySlider.addEventListener('input', (e) => {
    const val = e.target.value;
    sensitivityVal.textContent = val + '%';

    chrome.runtime.sendMessage({ action: 'GET_SETTINGS' }, (res) => {
      if (res && res.settings) {
        const updated = { ...res.settings, sensitivity: parseFloat(val) / 100 };
        chrome.runtime.sendMessage({ action: 'UPDATE_SETTINGS', settings: updated });
      }
    });
  });

  // 5. Open Intelligence Dashboard
  const btnDashboard = document.getElementById('btnDashboard');
  if (btnDashboard) {
    btnDashboard.addEventListener('click', () => {
      chrome.tabs.create({ url: 'http://127.0.0.1:8000/dashboard/' });
    });
  }

  // 6. Open Options page
  btnOptions.addEventListener('click', () => {
    if (chrome.runtime.openOptionsPage) {
      chrome.runtime.openOptionsPage();
    } else {
      window.open(chrome.runtime.getURL('options/options.html'));
    }
  });
});
