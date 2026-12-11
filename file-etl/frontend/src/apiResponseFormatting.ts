function isRecord(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

function entityLines(value: Record<string, unknown>, indentation: string): string {
  const properties = Object.entries(value).filter(([, property]) => property !== undefined);
  if (!properties.length) return `${indentation}{}`;
  const lines = properties.map(([name, property]) => `${indentation}  ${JSON.stringify(name)}: ${JSON.stringify(property)}`);
  return `${indentation}{\n${lines.join(",\n")}\n${indentation}}`;
}

/** Change whitespace only: nested attribute values remain complete JSON values. */
export function jsonWithPropertyLines(value: unknown): string {
  if (Array.isArray(value) && value.every(isRecord)) {
    return value.length ? `[\n${value.map((entity) => entityLines(entity, "  ")).join(",\n")}\n]` : "[]";
  }
  if (isRecord(value)) return entityLines(value, "");
  return JSON.stringify(value, null, 2) ?? "null";
}
