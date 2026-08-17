/**
 * 两类账号页面共用的授权行控制器。
 * 页面模块只负责调用自己的API，不再重复日期联动、左滑、激活和注销逻辑。
 */
import {
  authorizationDays, DEFAULT_AUTHORIZATION_DAYS, endFromDays,
  beijingInputToUtcIso, utcIsoToBeijingInput,
} from "./authorization-editor.js";
import { attachSwipeActions, availableSwipeActions } from "./swipe-actions.js";
import { beijingTime } from "./format.js";

/** 处理authorizationState对应的前端交互。 */
export function authorizationState(item) {
  const start = item.authorization_starts_at || new Date().toISOString();
  const end = item.authorization_expires_at
    || endFromDays(start, DEFAULT_AUTHORIZATION_DAYS).toISOString();
  return {
    start, end,
    days: Math.max(1, Math.round(
      item.authorization_duration_days ?? authorizationDays(start, end),
    )),
  };
}

/** 处理swipeActionMarkup对应的前端交互。 */
export function swipeActionMarkup(role, status) {
  const actions = availableSwipeActions(role, status);
  return `${actions.includes("activate") ? '<button class="activate-account">激活</button>' : ""}
    ${actions.includes("delete") ? '<button class="delete-account">注销</button>' : ""}`;
}

/** 联动授权截止时间与授权天数输入框。 */
export function bindAuthorizationFields(row, markDirty = () => {}) {
  const endInput = row.querySelector(".account-end");
  const daysInput = row.querySelector(".account-days");
  if (!endInput || !daysInput) return;
  endInput.addEventListener("input", markDirty);
  daysInput.addEventListener("input", markDirty);
  endInput.addEventListener("change", () => {
    daysInput.value = String(Math.max(1, Math.round(
      authorizationDays(row.dataset.start, beijingInputToUtcIso(endInput.value)),
    )));
  });
  daysInput.addEventListener("change", () => {
    const integerDays = Math.max(1, Math.round(Number(daysInput.value) || 1));
    daysInput.value = String(integerDays);
    endInput.value = utcIsoToBeijingInput(
      endFromDays(row.dataset.start, integerDays),
    );
  });
}

/** 处理prepareReauthorization对应的前端交互。 */
function prepareReauthorization(row, swipeController, markDirty) {
  swipeController.disable();
  const start = new Date().toISOString();
  row.dataset.start = start;
  row.dataset.status = "ACTIVE";
  row.querySelector(".account-start-label").textContent = beijingTime(start);
  row.querySelector(".account-end").value = utcIsoToBeijingInput(
    endFromDays(start, DEFAULT_AUTHORIZATION_DAYS),
  );
  row.querySelector(".account-days").value = String(DEFAULT_AUTHORIZATION_DAYS);
  row.querySelectorAll("input, select, .save-account").forEach(node => { node.disabled = false; });
  const revoke = row.querySelector(".revoke-account");
  if (revoke) revoke.disabled = true;
  const pill = row.querySelector(".status-pill.disabled");
  if (pill) { pill.textContent = "待保存"; pill.className = "status-pill active"; }
  row.classList.remove("revoked");
  markDirty();
}

/** 复用账号激活、左滑和逻辑注销行为。 */
export function bindAccountLifecycle(row, {
  role, status, markDirty = () => {}, onDelete = async () => {},
}) {
  const actionArea = row.querySelector(".account-row-actions");
  const swipeController = actionArea?.children.length
    ? attachSwipeActions(row) : { disable() {} };
  row.querySelector(".activate-account")?.addEventListener(
    "click", () => prepareReauthorization(row, swipeController, markDirty),
  );
  row.querySelector(".delete-account")?.addEventListener("click", async () => {
    if (!availableSwipeActions(role, status).includes("delete")) return;
    if (!confirm("确认注销该账号？账号名和历史记录将永久保留。")) return;
    await onDelete();
  });
  return swipeController;
}
