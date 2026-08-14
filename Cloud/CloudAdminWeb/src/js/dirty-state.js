/** 创建一个与具体页面无关的未保存修改状态。 */
export function createDirtyState() {
  let dirty = false;
  return {
    mark() { dirty = true; },
    clear() { dirty = false; },
    isDirty() { return dirty; },
  };
}
