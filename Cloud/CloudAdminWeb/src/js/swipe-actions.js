/** 根据管理员角色与账号状态，返回左滑后允许显示的操作。 */
export function availableSwipeActions(role, accountStatus) {
  if (accountStatus !== "DISABLED") return [];
  return role === "SUPER_ADMIN" ? ["activate", "delete"] : ["activate"];
}

/** 计算向左拖动距离，右滑不移动，且不超过操作区宽度。 */
export function swipeOffset(startX, currentX, maximumWidth) {
  return Math.max(-Math.abs(maximumWidth), Math.min(0, currentX - startX));
}

/**
 * 给单个账号行绑定鼠标/触摸左滑行为。
 * row 内需要存在 `.account-row-content` 和 `.account-row-actions`。
 */
export function attachSwipeActions(row) {
  const content = row.querySelector(".account-row-content");
  const actionArea = row.querySelector(".account-row-actions");
  if (!content || !actionArea) return { disable() {} };

  let startX = null;
  let opened = false;
  const width = () => actionArea.getBoundingClientRect().width;
  const setOffset = value => {
    content.style.transform = `translateX(${value}px)`;
  };

  const onPointerDown = event => {
    startX = event.clientX;
    content.setPointerCapture?.(event.pointerId);
  };
  const onPointerMove = event => {
    if (startX === null) return;
    const base = opened ? -width() : 0;
    setOffset(Math.max(-width(), Math.min(0, base + event.clientX - startX)));
  };
  const onPointerUp = event => {
    if (startX === null) return;
    const movement = event.clientX - startX;
    if (movement < -35) opened = true;
    if (movement > 35) opened = false;
    setOffset(opened ? -width() : 0);
    startX = null;
  };

  content.addEventListener("pointerdown", onPointerDown);
  content.addEventListener("pointermove", onPointerMove);
  content.addEventListener("pointerup", onPointerUp);
  content.addEventListener("pointercancel", onPointerUp);
  const disable = () => {
    opened = false;
    startX = null;
    setOffset(0);
    actionArea.hidden = true;
    content.removeEventListener("pointerdown", onPointerDown);
    content.removeEventListener("pointermove", onPointerMove);
    content.removeEventListener("pointerup", onPointerUp);
    content.removeEventListener("pointercancel", onPointerUp);
  };
  return { disable };
}
