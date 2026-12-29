// Drop this helper into FrameNote v2's sidepanel.js to sync captured frames to your deployed Flask API.

async function syncFrameToCloud(apiBaseUrl, authToken, video, frame) {
  const res = await fetch(`${apiBaseUrl}/api/sync/frame`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${authToken}`
    },
    body: JSON.stringify({
      id: frame.id,
      video_id: video.videoId,
      video_title: video.title,
      channel: video.channel,
      source_url: video.url,
      timestamp: frame.timestamp,
      image_data: frame.dataUrl,
      note: frame.note,
      label: frame.label,
      source: frame.source
    })
  });
  return res.json(); // { ok: true, notebook_id: "...", share_url: "/share/..." }
}
