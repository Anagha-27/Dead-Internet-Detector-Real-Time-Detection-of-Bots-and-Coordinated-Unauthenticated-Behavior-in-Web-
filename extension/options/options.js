// Dead Internet Detector - Options Page Script (Steps 45 & 46)

document.addEventListener('DOMContentLoaded', () => {
  // ── Step 46: First-run privacy notice ────────────────────────────────────
  const privacyBanner   = document.getElementById('privacyBanner');
  const btnAcceptPrivacy = document.getElementById('btnAcceptPrivacy');
  const params          = new URLSearchParams(window.location.search);

  chrome.storage.local.get(['did_privacy_accepted'], (result) => {
    if (params.get('firstRun') === '1' && !result.did_privacy_accepted) {
      privacyBanner.style.display = 'flex';
    }
  });

  btnAcceptPrivacy && btnAcceptPrivacy.addEventListener('click', () => {
    chrome.runtime.sendMessage({ action: 'ACCEPT_PRIVACY' }, () => {
      privacyBanner.style.display = 'none';
    });
  });

  // ── Step 45: Sensitivity slider (display-only filter) ───────────────────
  const sensitivitySlider = document.getElementById('sensitivitySlider');
  const sensitivityVal    = document.getElementById('sensitivityVal');
  const sensitivityNote   = document.getElementById('sensitivityNote');

  // Labels shown at each sensitivity tier (display-only, no backend change)
  function getSensitivityNote(val) {
    if (val <= 20) return 'Showing: all detections including low-confidence results';
    if (val <= 45) return 'Showing: Human, AI Generated, Suspicious, Bot Network';
    if (val <= 65) return 'Showing: AI Generated, Suspicious, Bot Network (≥50% confidence)';
    if (val <= 85) return 'Showing: Suspicious and Bot Network only (≥70% confidence)';
    return 'Showing: Bot Network only (≥85% confidence)';
  }

  function updateSensitivityUI(val) {
    sensitivityVal.textContent = val + '%';
    sensitivityNote.textContent = getSensitivityNote(parseInt(val, 10));
  }

  sensitivitySlider.addEventListener('input', (e) => {
    updateSensitivityUI(e.target.value);
  });

  // ── Platform & feature toggles ───────────────────────────────────────────
  const toggleYoutube   = document.getElementById('toggleYoutube');
  const toggleReddit    = document.getElementById('toggleReddit');
  const toggleTwitter   = document.getElementById('toggleTwitter');
  const toggleInstagram = document.getElementById('toggleInstagram');
  const toggleFlipkart      = document.getElementById('toggleFlipkart');
  const toggleProfile   = document.getElementById('toggleProfile');
  const toggleContent   = document.getElementById('toggleContent');
  const toggleNetwork   = document.getElementById('toggleNetwork');
  const backendUrlEl    = document.getElementById('backendUrl');
  const apiKeyEl        = document.getElementById('apiKey');
  const btnSave         = document.getElementById('btnSave');
  const saveStatus      = document.getElementById('saveStatus');

  // Load existing settings
  chrome.runtime.sendMessage({ action: 'GET_SETTINGS' }, (res) => {
    if (!res || !res.settings) return;
    const s = res.settings;

    const sens = Math.round((s.sensitivity || 0.5) * 100);
    sensitivitySlider.value = sens;
    updateSensitivityUI(sens);

    if (s.enabledPlatforms) {
      toggleYoutube.checked   = !!s.enabledPlatforms.youtube;
      toggleReddit.checked    = !!s.enabledPlatforms.reddit;
      toggleTwitter.checked   = !!s.enabledPlatforms.twitter;
      toggleInstagram.checked = !!s.enabledPlatforms.instagram;
      if (toggleFlipkart) toggleFlipkart.checked = s.enabledPlatforms.flipkart !== false;
    }
    if (s.detectionFeatures) {
      toggleProfile.checked = !!s.detectionFeatures.profile;
      toggleContent.checked = !!s.detectionFeatures.content;
      toggleNetwork.checked = !!s.detectionFeatures.network;
    }
    if (s.backendUrl) backendUrlEl.value = s.backendUrl;
    if (s.apiKey)     apiKeyEl.value     = s.apiKey;
  });

  // Save button
  btnSave.addEventListener('click', () => {
    const updated = {
      sensitivity: parseFloat(sensitivitySlider.value) / 100,
      enabledPlatforms: {
        youtube:   toggleYoutube.checked,
        reddit:    toggleReddit.checked,
        twitter:   toggleTwitter.checked,
        instagram: toggleInstagram.checked,
        flipkart:  toggleFlipkart ? toggleFlipkart.checked : true
      },
      detectionFeatures: {
        profile: toggleProfile.checked,
        content: toggleContent.checked,
        network: toggleNetwork.checked
      },
      backendUrl: backendUrlEl.value.trim() || 'http://localhost:8000',
      apiKey:     apiKeyEl.value.trim()
    };

    chrome.runtime.sendMessage({ action: 'UPDATE_SETTINGS', settings: updated }, () => {
      saveStatus.textContent = '✓ Saved';
      setTimeout(() => { saveStatus.textContent = ''; }, 2500);
    });
  });
});
