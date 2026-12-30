let CODEX = null;

const $ = (sel) => document.querySelector(sel);

function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}

async function api(path, opts = {}) {
  const res = await fetch(path, Object.assign({
    headers: { "Content-Type": "application/json" },
  }, opts));
  return res.json();
}

function render(tab) {
  $("#tab-jobs").classList.toggle("active", tab === "jobs");
  $("#tab-gestures").classList.toggle("active", tab === "gestures");
  const body = $("#codex-body");
  if (tab === "jobs") {
    body.innerHTML = CODEX.jobs.map((j) => `
      <div class="codex-item">
        <h3>${escapeHtml(j.name)}</h3>
        <div class="line"><b>能力</b>：${escapeHtml(j.ability)}</div>
        <div class="line"><b>触发</b>：${escapeHtml(j.trigger)}</div>
        <div class="line"><b>细节</b>：${escapeHtml(j.detail)}</div>
        <div class="story-box">
          <b>小故事</b>
          <div class="story-text" id="story-view-${j.id}">${j.story ? escapeHtml(j.story) : "（待填写）"}</div>
          <div class="story-actions">
            <button onclick="editStory(${j.id})">${j.story ? "编辑故事" : "填写故事"}</button>
          </div>
        </div>
      </div>`).join("");
  } else {
    body.innerHTML = CODEX.gestures.map((g) => `
      <div class="codex-item">
        <h3>#${g.id} ${escapeHtml(g.name)}${g.cost ? `<span class="cost">${escapeHtml(String(g.cost))} 弹</span>` : ""}</h3>
        <div class="line"><b>速查</b>：${escapeHtml(g.brief)}</div>
        <div class="line">${escapeHtml(g.desc)}</div>
      </div>`).join("");
  }
}

window.editStory = (jobId) => {
  const job = CODEX.jobs.find((j) => j.id === jobId);
  const view = document.getElementById("story-view-" + jobId);
  view.innerHTML = `<textarea id="story-input-${jobId}">${escapeHtml(job.story)}</textarea>
    <div class="story-actions">
      <button onclick="saveStory(${jobId})">保存</button>
      <button onclick="render('jobs')">取消</button>
    </div>`;
};

window.saveStory = async (jobId) => {
  const val = document.getElementById("story-input-" + jobId).value;
  CODEX = await api("/api/codex/story", {
    method: "POST",
    body: JSON.stringify({ job_id: jobId, story: val }),
  });
  render("jobs");
};

document.addEventListener("DOMContentLoaded", async () => {
  $("#tab-jobs").onclick = () => render("jobs");
  $("#tab-gestures").onclick = () => render("gestures");
  CODEX = await api("/api/codex?t=" + Date.now());
  render("jobs");
});
