import {request, showError} from "./api.js";

const form = document.querySelector("form[data-kind]");
let readData;

const schemaEditor = document.querySelector("[data-autosize]");
if (schemaEditor) {
  const resize = () => {
    schemaEditor.style.height = "auto";
    schemaEditor.style.height = `${schemaEditor.scrollHeight + 2}px`;
  };
  const parent = form.elements.parent_id;
  const inherits = form.elements.inherit_parent_schema;
  const schemas = JSON.parse(document.querySelector("#schemas").textContent);
  const hint = document.querySelector("#inherited-schema-hint");
  let ownSchema = schemaEditor.value;

  const updateSchema = () => {
    if (!schemaEditor.readOnly) ownSchema = schemaEditor.value;
    if (!parent.value) inherits.checked = false;
    inherits.disabled = !parent.value;
    schemaEditor.readOnly = inherits.checked;
    hint.hidden = !inherits.checked;
    schemaEditor.value = inherits.checked ? JSON.stringify(schemas[parent.value], null, 2) : ownSchema;
    resize();
  };
  inherits.addEventListener("change", updateSchema);
  parent.addEventListener("change", updateSchema);
  schemaEditor.addEventListener("input", resize);
  window.addEventListener("resize", resize);
  updateSchema();
}

const picker = document.querySelector("[data-column-scope]");
if (picker) {
  const key = `flexventory.columns.${picker.dataset.columnScope}`;
  const inputs = [...picker.querySelectorAll("input")];
  const cells = document.querySelectorAll("[data-column]");
  let visible = new Set();
  try { visible = new Set(JSON.parse(localStorage.getItem(key) || "[]")); }
  catch {}
  const apply = () => {
    for (const input of inputs) input.checked = visible.has(input.value);
    for (const cell of cells) cell.hidden = !visible.has(cell.dataset.column);
  };
  picker.addEventListener("change", ({target}) => {
    if (target.checked) visible.add(target.value);
    else visible.delete(target.value);
    apply();
    try { localStorage.setItem(key, JSON.stringify([...visible])); }
    catch {}
  });
  apply();
}

if (form?.dataset.kind === "record") {
  const schemas = JSON.parse(document.querySelector("#schemas").textContent);
  const options = JSON.parse(document.querySelector("#reference-options").textContent);
  const fields = document.querySelector("#fields");
  const raw = document.querySelector("#record-json");
  const rawLabel = document.querySelector("#json-label");
  const toggle = document.querySelector("#toggle-json");
  const type = form.elements.object_type_id;
  let jsonMode = false;
  let readers = [];

  function input(schema, value, required, target, nullable = false) {
    const label = document.createElement("label");
    const choices = target ? options[target] || [] : null;
    const control = document.createElement(choices || schema.enum || schema.type === "boolean" ? "select" : "input");
    label.textContent = schema.title || "Значение";
    if (required) label.append(" *");
    if (control.tagName === "SELECT") {
      control.add(new Option(nullable ? "Не установлено" : "Выберите значение", nullable ? "null" : ""));
      for (const [id, name] of choices || []) control.add(new Option(name, JSON.stringify(id)));
      for (const option of choices ? [] : schema.enum || [true, false]) {
        control.add(new Option(typeof option === "boolean" ? option ? "Да" : "Нет" : String(option), JSON.stringify(option)));
      }
      const selected = JSON.stringify(value);
      if (choices && value != null && !choices.some(([id]) => id === value)) {
        control.add(new Option("Текущая ссылка недоступна", selected));
      }
      control.value = selected ?? (nullable ? "null" : "");
    } else {
      control.type = ["integer", "number"].includes(schema.type) ? "number" : "text";
      if (control.type === "number") control.step = schema.type === "integer" ? "1" : "any";
      if (schema.minimum !== undefined) control.min = schema.minimum;
      if (schema.maximum !== undefined) control.max = schema.maximum;
      if (schema.minLength !== undefined) control.minLength = schema.minLength;
      if (schema.maxLength !== undefined) control.maxLength = schema.maxLength;
      control.value = value ?? "";
    }
    control.required = required;
    label.append(control);
    if (schema.description) {
      const hint = document.createElement("small");
      hint.textContent = schema.description;
      label.append(hint);
    }
    return {label, control, read: () => control.value === "" ? undefined : control.tagName === "SELECT" ? JSON.parse(control.value) : control.type === "number" ? Number(control.value) : control.value};
  }

  function simple(schema) {
    return schema && (["string", "integer", "number", "boolean"].includes(schema.type)
      || schema["x-reference"] && Array.isArray(schema.type) && schema.type.includes("string") && schema.type.includes("null"))
      && !["$ref", "allOf", "anyOf", "oneOf", "if", "const"].some(key => key in schema);
  }

  function render(data) {
    const schema = schemas[type.value];
    const properties = schema.properties || {};
    readers = [];
    fields.replaceChildren();
    const supported = Object.keys(data).every(key => key in properties)
      && !["$ref", "allOf", "anyOf", "oneOf", "if", "patternProperties"].some(key => key in schema)
      && Object.values(properties).every(field => simple(field) || field?.type === "array"
        && !field.prefixItems && simple(field.items));
    jsonMode = !supported;
    fields.hidden = jsonMode;
    rawLabel.hidden = !jsonMode;
    toggle.hidden = !supported;
    toggle.textContent = "Редактировать JSON";
    raw.value = JSON.stringify(data, null, 2);
    if (!supported) return;
    const controls = new Map();
    for (const [key, property] of Object.entries(properties)) {
      const required = (schema.required || []).includes(key);
      const value = Object.hasOwn(data, key) ? data[key] : property.default;
      if (property.type === "array") {
        const group = document.createElement("fieldset");
        const legend = document.createElement("legend");
        legend.textContent = (property.title || key) + (required ? " *" : "");
        const rows = document.createElement("div");
        const minimum = property.minItems ?? 0;
        const maximum = property.maxItems ?? Infinity;
        const fixed = minimum === maximum;
        const target = property.items["x-reference"]?.object_type_id;
        const allowsNull = target && Array.isArray(property.items.type) && property.items.type.includes("null");
        const button = document.createElement("button");
        button.type = "button";
        button.className = "secondary";
        button.textContent = "+ Добавить позицию";
        let entries = [];

        function refresh() {
          button.disabled = entries.length >= maximum;
          entries.forEach(({field, remove}, index) => {
            field.label.firstChild.textContent = `${property.items.title || "Позиция"} ${index + 1}`;
            field.control.required = !allowsNull && (!target || index < minimum);
            remove.disabled = entries.length <= minimum;
          });
        }

        function add(value) {
          const nullable = Boolean(allowsNull && (fixed || value === null));
          const field = input(property.items, value, false, target, nullable);
          const row = document.createElement("div");
          row.className = "array-row";
          const remove = document.createElement("button");
          remove.type = "button";
          remove.className = "secondary";
          remove.textContent = "Убрать";
          const entry = {field, remove};
          remove.onclick = () => {
            entries = entries.filter(item => item !== entry);
            row.remove();
            refresh();
          };
          entries.push(entry);
          row.append(field.label);
          if (!fixed) row.append(remove);
          rows.append(row);
          refresh();
        }

        button.onclick = () => add(undefined);
        group.append(legend, rows);
        if (!fixed) group.append(button);
        for (const item of value || []) add(item);
        const initialCount = Math.max(minimum, target && !fixed && maximum > 0 && value === undefined ? 1 : 0);
        while (entries.length < initialCount) add(undefined);
        refresh();
        fields.append(group);
        readers.push([key, () => {
          const values = entries.map(({field}) => field.read()).filter(value => value !== undefined);
          return values.length || required || value !== undefined ? values : undefined;
        }]);
      } else {
        const field = input({...property, title: property.title || key}, value, required, property["x-reference"]?.object_type_id);
        fields.append(field.label);
        controls.set(key, field);
        readers.push([key, field.read]);
      }
    }

    for (const [key, property] of Object.entries(properties)) {
      const reference = property["x-reference"];
      const source = controls.get(key);
      if (!source || !reference?.fallback) continue;

      const filled = new Set();
      const update = () => {
        const selected = options[reference.object_type_id]?.find(([id]) => id === source.read());
        const defaults = selected?.[2] || {};
        for (const [local, remote] of Object.entries(reference.fallback)) {
          const field = controls.get(local);
          if (!field || (field.read() !== undefined && !filled.has(local))) continue;

          const value = Object.hasOwn(defaults, remote) ? defaults[remote] : null;
          field.control.value = value == null ? "" : field.control.tagName === "SELECT"
            ? JSON.stringify(value) : String(value);
          if (field.read() !== undefined) filled.add(local);
          else filled.delete(local);
        }
      };
      for (const local of Object.keys(reference.fallback)) {
        controls.get(local)?.control.addEventListener("input", () => filled.delete(local));
      }
      source.control.addEventListener("change", update);
      update();
    }
  }

  readData = () => jsonMode ? JSON.parse(raw.value) : Object.fromEntries(readers.map(([key, read]) => [key, read()]).filter(([, value]) => value !== undefined));
  toggle.onclick = () => {
    try {
      if (jsonMode) render(JSON.parse(raw.value));
      else {
        raw.value = JSON.stringify(readData(), null, 2);
        jsonMode = true;
        fields.hidden = true;
        for (const control of fields.querySelectorAll("input, select")) control.disabled = true;
        rawLabel.hidden = false;
        toggle.textContent = "Показать поля";
      }
    } catch (error) { showError(form, error); }
  };
  let previousType = type.value;
  type.onchange = () => {
    try {
      const data = readData();
      render(data);
      previousType = type.value;
    } catch (error) { type.value = previousType; showError(form, error); }
  };
  render(JSON.parse(document.querySelector("#record-data").textContent));
}

if (form) form.addEventListener("submit", async event => {
  event.preventDefault();
  const button = event.submitter;
  button.disabled = true;
  form.querySelector(".error").hidden = true;
  try {
    const name = form.elements.name.value;
    const isType = form.dataset.kind === "type";
    const id = form.dataset.id;
    const payload = isType
      ? {name, parent_id: form.elements.parent_id.value || null, inherit_parent_schema: form.elements.inherit_parent_schema.checked}
      : {name, object_type_id: form.elements.object_type_id.value, data: readData()};
    if (isType && !payload.inherit_parent_schema) {
      payload.instance_schema = JSON.parse(form.elements.instance_schema.value);
    } else if (isType && !id) {
      payload.instance_schema = {type: "object", properties: {}, additionalProperties: false};
    }
    const base = `/api/v1/${isType ? "object-types" : "records"}`;
    const result = await request(id ? `${base}/${id}` : base, id ? "PATCH" : "POST", payload);
    location.href = isType ? `/?object_type_id=${result.id}` : `/records/${result.id}`;
  } catch (error) { showError(form, error); }
  finally { button.disabled = false; }
});

for (const button of document.querySelectorAll("[data-delete]")) {
  button.onclick = async () => {
    if (!confirm("Удалить? Это действие нельзя отменить.")) return;
    button.disabled = true;
    try {
      await request(button.dataset.delete, "DELETE");
      location.href = button.dataset.redirect;
    } catch (error) { showError(button.closest(".panel"), error); }
    finally { button.disabled = false; }
  };
}


for (const accountForm of document.querySelectorAll("form[data-auth-action]")) {
  accountForm.addEventListener("submit", async event => {
    event.preventDefault();
    const button = event.submitter;
    if (button) button.disabled = true;
    const success = accountForm.querySelector("[data-success]");
    if (success) success.hidden = true;
    accountForm.querySelector(".error").hidden = true;
    try {
      const data = Object.fromEntries(new FormData(accountForm));
      if ("is_active" in data) data.is_active = data.is_active === "true";
      await request(accountForm.dataset.authAction, accountForm.dataset.method || "POST", data);
      if (accountForm.dataset.redirect) location.assign(accountForm.dataset.redirect);
      else if (success) {
        accountForm.reset();
        success.hidden = false;
      } else location.reload();
    } catch (error) {
      showError(accountForm, error);
    } finally {
      if (button) button.disabled = false;
    }
  });
}
