/**
 * The advisory API intentionally returns compatible summary, action and rule fields.
 * Render each distinct instruction once, keeping its rule provenance attached to it.
 */
export type AdvisoryRuleDisplay = {
  kind: string;
  text: string;
  rule_ids: string[];
  sources?: Array<{ name: string; url?: string | null }>;
  verified?: boolean;
};

const normal = (text: string) => text.normalize('NFC').trim().replace(/\s+/g, ' ').replace(/[।.!?]+$/u, '');

function uniqueText(items: readonly string[]): string[] {
  const seen = new Set<string>();
  return items.map((item) => item.trim()).filter((item) => {
    const key = normal(item);
    if (!key || seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}

export function prepareAdvisoryDisplay(
  advisoryText: string,
  actions: readonly string[],
  rules: readonly AdvisoryRuleDisplay[],
  precaution: string | undefined,
) {
  const actionItems = uniqueText(actions);
  const actionKeys = new Set(actionItems.map(normal));
  const actionRules = new Map<string, AdvisoryRuleDisplay[]>();
  const uniqueRules = new Map<string, AdvisoryRuleDisplay>();
  for (const rule of rules) {
    const key = normal(rule.text);
    if (!key) continue;
    const groupKey = JSON.stringify([rule.kind, key]);
    const previous = uniqueRules.get(groupKey);
    if (previous) {
      previous.rule_ids = [...new Set([...previous.rule_ids, ...rule.rule_ids])];
      const sources = [...(previous.sources ?? []), ...(rule.sources ?? [])];
      previous.sources = sources.filter((source, index) =>
        sources.findIndex((item) => item.name === source.name && item.url === source.url) === index,
      );
      previous.verified = Boolean(previous.verified && rule.verified);
    } else {
      uniqueRules.set(groupKey, { ...rule, rule_ids: [...rule.rule_ids], sources: [...(rule.sources ?? [])] });
    }
  }
  const ruleOnlyItems: AdvisoryRuleDisplay[] = [];
  for (const item of uniqueRules.values()) {
    const key = normal(item.text);
    if (item.kind === 'do' && actionKeys.has(key)) {
      actionRules.set(key, [...(actionRules.get(key) ?? []), item]);
    } else {
      ruleOnlyItems.push(item);
    }
  }
  const publishedKeys = new Set([...actionKeys, ...Array.from(uniqueRules.values(), (rule) => normal(rule.text))]);
  const summaryLines = uniqueText(advisoryText.split(/\r?\n/)).filter((line) => !publishedKeys.has(normal(line)));
  const cleanPrecaution = precaution?.replace(/^পরামর্শ:\s*/, '').trim() ?? '';
  const dontAggregate = ruleOnlyItems.filter((item) => item.kind === 'dont').map((item) => item.text).join(' ');
  const precautionText = cleanPrecaution && !publishedKeys.has(normal(cleanPrecaution))
    && normal(cleanPrecaution) !== normal(dontAggregate) ? cleanPrecaution : '';
  return {
    actionItems,
    rulesForAction: (text: string) => actionRules.get(normal(text)) ?? [],
    ruleOnlyItems,
    summaryLines,
    precautionText,
  };
}
