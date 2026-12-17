async function studioDownload(source, mode) {
  try {
    const url = new URL(source, location.href);
    const extension = url.pathname.match(/\.([a-z0-9]{2,5})$/i);
    const kind = mode === "video" || mode === "audio" ? mode : "image";
    const fallback = {
      video: "mp4",
      audio: "mp3",
      image: "png"
    };
    const filename = "rita-studio-" + kind + "-" + Date.now() + "." + (extension ? extension[1] : fallback[kind]);
    const stableMedia = url.origin === "" && /^\/media\/(uploads\/)?[a-z0-9_.-]+$/i.test(url.pathname);
    if (url.origin === "" || stableMedia) {
      const form = document.createElement("form");
      form.method = "POST";
      form.action = "/studio/api/media-download";
      for (const [name, value] of Object.entries({
        url: url.href,
        filename: filename
      })) {
        const input = document.createElement("input");
        input.type = "hidden";
        input.name = name;
        input.value = value;
        form.appendChild(input);
      }
      document.body.appendChild(form);
      try {
        form.submit();
      } finally {
        form.remove();
      }
      return;
    }
    const response = await fetch(url.href);
    if (!response.ok) throw new Error("Download failed");
    const objectUrl = URL.createObjectURL(await response.blob());
    const link = document.createElement("a");
    link.href = objectUrl;
    link.download = filename;
    document.body.appendChild(link);
    try {
      link.click();
    } finally {
      link.remove();
      setTimeout(() => URL.revokeObjectURL(objectUrl), 6e4);
    }
  } catch (error) {
    window.alert("Network error — try again.");
  }
}
