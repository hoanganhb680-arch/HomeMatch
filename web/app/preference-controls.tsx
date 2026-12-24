import type { Field } from "./contracts";
import { catalogGroups, groupLabels, optionLabels, priorityLabel, valueUnit, type Draft } from "./preference-model";

type ValueProps = { draft: Draft; fields: Field[]; change: (patch: Partial<Draft>) => void };

export function editGroups(fields: Field[]) {
  const groups = catalogGroups.map(group => ({
    name: group.name, fields: fields.filter(field => group.groups.includes(field.group)),
  }));
  const extra = fields.filter(field => !catalogGroups.some(group => group.groups.includes(field.group)));
  if (extra.length) groups.push({ name: "Tiêu chí khác", fields: extra });
  return groups.filter(group => group.fields.length > 0);
}

function RankedList({order, label, onChange}: {
  order: string[]; label: (key: string) => string; onChange: (order: string[]) => void;
}) {
  function move(index: number, next: number) {
    const updated = [...order];
    [updated[index], updated[next]] = [updated[next], updated[index]];
    onChange(updated);
  }
  return <>
      {!!order.length && <ol>
        {order.map((key, index) => <li key={key}>
          <span>{label(key)}</span>
          <div className="preference-order-actions">
            <button className="icon-button" type="button" disabled={index === 0}
              aria-label={`Đưa ${label(key)} lên`} onClick={() => move(index, index - 1)}>↑</button>
            <button className="icon-button" type="button" disabled={index === order.length - 1}
              aria-label={`Đưa ${label(key)} xuống`} onClick={() => move(index, index + 1)}>↓</button>
            <button className="icon-button" type="button" aria-label={`Bỏ ${label(key)} khỏi thứ tự`}
              onClick={() => onChange(order.filter(value => value !== key))}>×</button>
          </div>
        </li>)}
      </ol>}
  </>;
}

function OrderedOptions({draft, change}: Pick<ValueProps, "draft" | "change">) {
  const remaining = draft.choices.filter(key => !draft.optionOrder.includes(key));
  const label = (key: string) => optionLabels[key] ?? key;
  return <div className="preference-priorities"><fieldset>
    <legend>Thứ tự ưu tiên giữa các lựa chọn</legend>
    <small>Những lựa chọn chưa xếp thứ tự được ưu tiên ngang nhau sau danh sách này.</small>
    <RankedList order={draft.optionOrder} label={label} onChange={optionOrder => change({optionOrder})} />
    {!!remaining.length && <select aria-label="Thêm lựa chọn ưu tiên" value="" onChange={event => {
      if (event.target.value) change({optionOrder: [...draft.optionOrder, event.target.value]});
    }}>
      <option value="">Thêm lựa chọn ưu tiên</option>
      {remaining.map(key => <option key={key} value={key}>{label(key)}</option>)}
    </select>}
  </fieldset></div>;
}

function PriorityChoices({ draft, fields, change }: ValueProps) {
  const groups = Object.entries(groupLabels)
    .filter(([key]) => key !== "priorities" && fields.some(field => field.group === key)
      && !fields.some(field => field.key === key));
  const criteria = fields.filter(field => field.key !== "priorities");
  const weightKeys = Object.keys(draft.weights);
  const addControl = (label: string, omit: string[], onChange: (key: string) => void) =>
    <select aria-label={label} value="" onChange={event => {
      if (event.target.value) onChange(event.target.value);
    }}>
      <option value="">{label}</option>
      {!!groups.length && <optgroup label="Nhóm tiêu chí">{groups.filter(([key]) => !omit.includes(key))
        .map(([key, name]) => <option key={key} value={key}>{name}</option>)}</optgroup>}
      <optgroup label="Tiêu chí cụ thể">{criteria.filter(field => !omit.includes(field.key))
        .map(field => <option key={field.key} value={field.key}>{field.label}</option>)}</optgroup>
    </select>;

  return <div className="preference-priorities">
    <fieldset>
      <legend>Thứ tự ưu tiên</legend>
      <RankedList order={draft.choices} label={key => priorityLabel(key, fields)} onChange={choices => change({choices})} />
      {draft.choices.length < 26 && addControl("Thêm vào thứ tự", draft.choices,
        key => change({ choices: [...draft.choices, key] }))}
    </fieldset>
    <fieldset>
      <legend>Trọng số từ 0 đến 100</legend>
      {weightKeys.map(key => <div className="preference-weight-row" key={key}>
        <label>{priorityLabel(key, fields)}
          <input type="number" min={0} max={100} step="any" required value={draft.weights[key]}
            onChange={event => change({ weights: { ...draft.weights, [key]: event.target.value } })} />
        </label>
        <button className="icon-button" type="button" aria-label={`Bỏ trọng số ${priorityLabel(key, fields)}`}
          onClick={() => change({ weights: Object.fromEntries(Object.entries(draft.weights).filter(([name]) => name !== key)) })}>×</button>
      </div>)}
      {addControl("Thêm trọng số", weightKeys, key => change({ weights: { ...draft.weights, [key]: "" } }))}
    </fieldset>
  </div>;
}

export function ValueControls({ field, draft, fields, change }: ValueProps & { field: Field }) {
  const boolean = field.kind === "boolean" || (field.kind === "pets" && !draft.custom);
  const multi = field.kind === "enum_list" || (field.kind === "pets" && draft.custom);
  const date = field.kind === "date_window";
  const months = field.kind === "month_range";
  const numeric = ["integer", "decimal", "month_range"].includes(field.kind);
  const unit = valueUnit(field);

  if (field.kind === "priorities") return <PriorityChoices draft={draft} fields={fields} change={change} />;
  return <>
    {field.kind === "pets" && <label>Chi tiết thú cưng
      <select value={draft.custom ? "types" : "boolean"} onChange={event => change({ custom: event.target.value === "types" })}>
        <option value="boolean">Có hoặc không</option><option value="types">Chọn loại thú cưng</option>
      </select>
    </label>}
    {(boolean || field.kind === "enum") && <label>Giá trị
      <select required value={draft.value} onChange={event => change({ value: event.target.value })}>
        <option value="">Chọn giá trị</option>
        {(boolean ? ["true", "false"] : field.options ?? []).map(value => <option key={value} value={value}>
          {value === "true" ? "Có" : value === "false" ? "Không" : optionLabels[value] ?? value}
        </option>)}
      </select>
    </label>}
    {multi && <fieldset className="preference-options">
      <legend>Giá trị</legend>
      {Array.from(new Set([...(field.options ?? []), ...draft.choices])).map(value => <label key={value}>
        <input type="checkbox" checked={draft.choices.includes(value)} onChange={event => {
          const choices = event.target.checked ? [...draft.choices, value] : draft.choices.filter(choice => choice !== value);
          change({choices, optionOrder: choices.length < 2 ? [] : draft.optionOrder.filter(key => choices.includes(key))});
        }} />{optionLabels[value] ?? value}
      </label>)}
    </fieldset>}
    {field.kind === "enum_list" && draft.choices.length > 1 && <OrderedOptions draft={draft} change={change} />}
    {!boolean && !multi && field.kind !== "enum" && <div className={date || months ? "preference-form-grid" : ""}>
      <label>{date ? "Từ ngày" : months ? "Số tháng tối thiểu" : "Giá trị"}
        <span className="preference-value-input">
          <input aria-label={date ? "Từ ngày" : months ? "Số tháng tối thiểu" : "Giá trị"}
            required value={draft.value} type={date ? "date" : numeric ? "number" : "text"}
            step={field.kind === "decimal" ? "any" : undefined} min={field.minimum ?? undefined}
            max={field.maximum ?? undefined} maxLength={field.kind === "text" ? 200 : undefined}
            onChange={event => change({ value: event.target.value })} />
          {unit && <span className="preference-unit">{unit}</span>}
        </span>
      </label>
      {(date || months) && <label>
        {date ? "Đến ngày (tùy chọn)" : "Số tháng tối đa (tùy chọn)"}
        <input type={date ? "date" : "number"} value={draft.end}
          min={date ? draft.value || undefined : field.minimum ?? undefined}
          max={field.maximum ?? undefined} onChange={event => change({ end: event.target.value })} />
      </label>}
    </div>}
  </>;
}
