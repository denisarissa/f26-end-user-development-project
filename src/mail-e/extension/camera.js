// mail-E — asks for the camera from a tab, because the side panel cannot (see gaze.js).
const status = document.getElementById('status')
document.getElementById('ask').addEventListener('click', async () => {
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ video: true })
    for (const track of stream.getTracks()) track.stop()
    status.textContent = 'Camera allowed for mail-E. Close this tab, go back to the panel and press gaze.'
    status.className = 'hint'
  } catch (e) {
    status.textContent = 'Not allowed: ' + (e && e.message || e)
      + ' — if Chrome did not ask, the camera is blocked for this extension: click the icon left of the address bar → Site settings → Camera → Allow, then try again.'
    status.className = 'warn'
  }
})
