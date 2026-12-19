const byId = id => document.getElementById(id);
const pet = byId('pet'), panel = byId('panel'), visible = byId('visible');
const settings = byId('settings'), message = byId('message');
let options = {}, resized = false;
function display() {
  byId('petValue').textContent = pet.value + '%';
  byId('panelValue').textContent = panel.value + '%';
}
for (const range of [pet, panel]) range.oninput = () => { resized = true; display(); };
byId('defaults').onclick = () => {
  pet.value = 100; panel.value = 75; visible.checked = true;
  resized = true; display();
};
document.querySelector('form').onsubmit = async event => {
  event.preventDefault();
  settings.disabled = true;
  try {
    const next = { ...options, visible: visible.checked };
    if (resized) next.scale = { revision: crypto.randomUUID(), pet: Number(pet.value), panel: Number(panel.value) };
    options = await magpie.options.set(next);
    resized = false;
    message.textContent = '已保存。若桌宠未更新，请在已安装插件中关闭再启用。';
  } catch {
    message.textContent = '保存失败，请稍后重试。';
  } finally { settings.disabled = false; }
};
(async () => {
  try {
    await magpie.ready;
    options = await magpie.options.get() || {};
    visible.checked = options.visible !== false;
    pet.value = options.scale?.pet ?? 100;
    panel.value = options.scale?.panel ?? 75;
    settings.disabled = false;
    message.textContent = '设置由本机 Magpie 保存。';
  } catch { message.textContent = '请在 Magpie 里打开此设置页。'; }
  display();
})();
