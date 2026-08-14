/** 渲染简单分页器；只负责页码状态，不关心具体业务数据。 */
export function renderPagination(container, page, pageSize, total, onChange) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  container.innerHTML = `
    <button data-page="${page - 1}" ${page <= 1 ? "disabled" : ""}>上一页</button>
    <span>第 ${page} / ${pages} 页，共 ${total} 条</span>
    <button data-page="${page + 1}" ${page >= pages ? "disabled" : ""}>下一页</button>`;
  container.querySelectorAll("button:not([disabled])").forEach(button => {
    button.addEventListener("click", () => onChange(Number(button.dataset.page)));
  });
}
