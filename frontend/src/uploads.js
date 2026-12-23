const MiB = 1024 * 1024;
const formats = { "image/jpeg": "jpg", "image/png": "png", "image/webp": "webp" };

async function shrink(file) {
  const url = URL.createObjectURL(file);
  try {
    const image = new Image();
    image.src = url;
    await image.decode();
    const scale = Math.min(1, 2400 / Math.max(image.naturalWidth, image.naturalHeight));
    const canvas = document.createElement("canvas");
    canvas.width = Math.max(1, Math.round(image.naturalWidth * scale));
    canvas.height = Math.max(1, Math.round(image.naturalHeight * scale));
    const ctx = canvas.getContext("2d");
    ctx.fillStyle = "#fff";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(image, 0, 0, canvas.width, canvas.height);
    const data = await new Promise(resolve => canvas.toBlob(resolve, "image/jpeg", 0.9));
    if (!data) throw new Error("Could not prepare this photo.");
    return new File([data], file.name.replace(/\.[^.]+$/, "") + ".jpg", { type: "image/jpeg" });
  } finally {
    URL.revokeObjectURL(url);
  }
}

export async function prepareFile(file, camera = false) {
  if (!file.size) throw new Error("Empty file. Choose another file.");
  if (file.size > 32 * MiB) throw new Error("Select a smaller photo or a PDF up to 10 MB.");
  let result = file;
  if (!/\.pdf$/i.test(file.name) && file.type !== "application/pdf") {
    const ext = formats[file.type];
    const supported = ext || /\.(jpe?g|webp|png)$/i.test(file.name);
    // Keep small screenshots intact. Normalize camera names, including repeated image.jpg.
    if (camera || (ext && !/\.(jpe?g|webp|png)$/i.test(file.name))) {
      result = new File([file], camera ? `Photo-${Date.now()}.${ext || "jpg"}` : `${file.name}.${ext}`, { type: file.type });
    }
    if (!supported || file.size > MiB) {
      try {
        const smaller = await shrink(result);
        if (!supported || smaller.size < result.size) result = smaller;
      } catch {
        if (!supported) throw new Error("Choose a JPG, PNG or WebP image, or a screenshot.");
      }
    }
  } else if (!/\.pdf$/i.test(file.name)) {
    result = new File([file], file.name + ".pdf", { type: "application/pdf" });
  }
  if (result.size > 10 * MiB) throw new Error("Each file must be under 10 MB after resizing.");
  return result;
}

// One file per request keeps partial successes visible and preserves server-side quotas.
export async function uploadFiles(api, files, camera, progress, ready, signal) {
  let cursor = 0;
  let stopped = false;
  const errors = [];
  const results = [];
  async function worker() {
    while (!stopped && !signal.aborted && cursor < files.length) {
      const i = cursor++;
      try {
        progress(i, "preparing");
        const file = await prepareFile(files[i], camera);
        if (signal.aborted || stopped) return;
        const form = new FormData();
        form.append("files", file);
        progress(i, "sending", 0);
        let sent = false;
        const response = await api.post("/upload-pdf", form, {
          timeout: 150000, signal,
          onUploadProgress: ({ loaded, total }) => {
            if (sent || signal.aborted || !total) return;
            if (loaded >= total) {
              sent = true;
              progress(i, "indexing");
            } else progress(i, "sending", Math.floor(loaded * 100 / total));
          },
        });
        sent = true;
        if (signal.aborted) return;
        const name = response.data.files[0].filename;
        results.push(name);
        ready(name);
        progress(i, "ready");
      } catch (err) {
        if (signal.aborted) return;
        if ([401, 403, 429, 503].includes(err.response?.status)) stopped = true;
        const detail = err.response?.data?.detail || (err.code === "ECONNABORTED"
          ? "Timed out. Refresh your file list before retrying." : err.message);
        errors.push(files[i].name + " — " + detail);
        progress(i, "failed");
      }
    }
  }
  // Match the backend's two upload slots. Decode photos one at a time on mobile.
  const parallel = files.length > 1 && files.every(f => /\.pdf$/i.test(f.name));
  await Promise.all(parallel ? [worker(), worker()] : [worker()]);
  if (cursor < files.length && !signal.aborted) errors.push(`${files.length - cursor} file(s) not sent.`);
  return { results, errors };
}
