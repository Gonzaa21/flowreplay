//! Aligns the steps of two runs and classifies each divergence.

use crate::db::Step;
use crate::matching::{Config, lookup, same};
use serde_json::Value;

pub fn diff(a: &[Step], b: &[Step], config: &Config) -> Vec<String> {
    const GAP: usize = 2;
    let pair = |i: usize, j: usize| {
        if a[i].tool != b[j].tool {
            2
        } else {
            usize::from(
                !config
                    .differing_fields(&a[i].tool, &a[i].args, &b[j].args)
                    .is_empty(),
            )
        }
    };

    // cost[i][j]: cheapest way to align a[i..] with b[j..].
    let (n, m) = (a.len(), b.len());
    let mut cost = vec![vec![0; m + 1]; n + 1];
    for i in (0..=n).rev() {
        for j in (0..=m).rev() {
            cost[i][j] = match (i < n, j < m) {
                (true, true) => (pair(i, j) + cost[i + 1][j + 1])
                    .min(GAP + cost[i + 1][j])
                    .min(GAP + cost[i][j + 1]),
                (true, false) => GAP + cost[i + 1][j],
                (false, true) => GAP + cost[i][j + 1],
                (false, false) => 0,
            };
        }
    }

    let mut out = Vec::new();
    let (mut i, mut j) = (0, 0);
    while i < n || j < m {
        if i < n && j < m && cost[i][j] == pair(i, j) + cost[i + 1][j + 1] {
            compare(&a[i], &b[j], config, &mut out);
            i += 1;
            j += 1;
        } else if i < n && cost[i][j] == GAP + cost[i + 1][j] {
            let s = &a[i];
            out.push(format!(
                "missing step     #{}: {} {}",
                s.seq, s.tool, s.args
            ));
            i += 1;
        } else {
            let s = &b[j];
            out.push(format!(
                "extra step       #{}: {} {}",
                s.seq, s.tool, s.args
            ));
            j += 1;
        }
    }
    out
}

fn compare(a: &Step, b: &Step, config: &Config, out: &mut Vec<String>) {
    if a.tool != b.tool {
        out.push(format!(
            "different tool   #{}: {} -> {}",
            a.seq, a.tool, b.tool
        ));
        return;
    }
    let fields = config.differing_fields(&a.tool, &a.args, &b.args);
    for field in &fields {
        out.push(format!(
            "different arg    #{}: {}.{field}: {} -> {}",
            a.seq,
            a.tool,
            lookup(&a.args, field).unwrap_or(&Value::Null),
            lookup(&b.args, field).unwrap_or(&Value::Null)
        ));
    }
    let results_match = match (&a.result, &b.result) {
        (Some(x), Some(y)) => same(x, y, false),
        (x, y) => x.is_none() && y.is_none(),
    };
    // A call with no recording has no result worth comparing.
    if fields.is_empty() && (!results_match || a.error != b.error) {
        out.push(format!("different result #{}: {}", a.seq, a.tool));
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    fn step(tool: &str, query: &str) -> Step {
        Step {
            seq: 1,
            tool: tool.into(),
            args: json!({ "query": query }),
            result: None,
            error: None,
            duration_ms: None,
        }
    }

    fn kinds(a: &[Step], b: &[Step]) -> Vec<String> {
        diff(a, b, &Config::default())
            .iter()
            .map(|line| line.split('#').next().unwrap().trim().to_string())
            .collect()
    }

    #[test]
    fn classifies_divergences() {
        let base = [step("search", "a"), step("order", "b")];
        assert!(kinds(&base, &base).is_empty());
        assert_eq!(kinds(&base, &base[..1]), ["missing step"]);
        assert_eq!(kinds(&base[..1], &base), ["extra step"]);
        assert_eq!(kinds(&base[..1], &[step("search", "z")]), ["different arg"]);
        assert_eq!(
            kinds(&base[..1], &[step("lookup", "a")]),
            ["different tool"]
        );
    }
}
