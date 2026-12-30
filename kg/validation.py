"""知识图谱质量校验与去重."""
import json
from kg.schema import SCHEMA


class ValidationReport:
    """校验报告."""

    def __init__(self):
        self.errors: list[str] = []
        self.warnings: list[str] = []
        self.stats: dict = {}

    def add_error(self, msg: str):
        self.errors.append(msg)

    def add_warning(self, msg: str):
        self.warnings.append(msg)

    def add_stat(self, key: str, value):
        self.stats[key] = value

    def has_errors(self) -> bool:
        return len(self.errors) > 0

    def __repr__(self) -> str:
        return (
            f"ValidationReport(errors={len(self.errors)}, "
            f"warnings={len(self.warnings)}, stats={self.stats})"
        )


def validate_entities(entities: dict[str, list[dict]]) -> ValidationReport:
    """校验实体数据质量。

    检查: ID唯一性、必填属性完整性、类型合理性。
    """
    report = ValidationReport()
    valid_entity_types = set(SCHEMA["entities"].keys())

    for etype, entity_list in entities.items():
        if etype not in valid_entity_types:
            report.add_warning(f"Unknown entity type '{etype}'")

        schema_def = SCHEMA["entities"].get(etype, {})
        required_fields = {
            prop for prop, spec in schema_def.items()
            if spec.get("required", False)
        }
        seen_ids = {}
        total = 0
        missing_req = 0

        for i, entity in enumerate(entity_list):
            total += 1
            eid = entity.get("id", "")

            # Check ID uniqueness
            if not eid:
                report.add_error(f"{etype}[{i}]: missing 'id'")
            elif eid in seen_ids:
                report.add_error(
                    f"{etype}: duplicate id '{eid}' at indices [{seen_ids[eid]}, {i}]"
                )
            else:
                seen_ids[eid] = i

            # Check required fields
            for field in required_fields:
                val = entity.get(field)
                if val is None or val == "":
                    missing_req += 1
                    report.add_error(
                        f"{etype}[{i}] (id={eid}): missing required field '{field}'"
                    )

        report.add_stat(f"{etype}_count", total)
        report.add_stat(f"{etype}_missing_required", missing_req)
        report.add_stat(f"{etype}_duplicate_ids", total - len(seen_ids))

    return report


def validate_relations(
    relations: dict[str, list[dict]],
    entities: dict[str, list[dict]],
) -> ValidationReport:
    """校验关系数据质量。

    检查: 关系的 from/to 指向存在实体、关系类型合法。
    """
    report = ValidationReport()
    valid_rel_types = set(SCHEMA["relations"].keys())

    # Build entity ID set
    all_entity_ids = set()
    for etype, entity_list in entities.items():
        for e in entity_list:
            all_entity_ids.add(e.get("id", ""))

    for rel_type, rel_list in relations.items():
        if rel_type not in valid_rel_types:
            report.add_warning(f"Unknown relation type '{rel_type}'")

        total = 0
        orphan_count = 0

        for i, rel in enumerate(rel_list):
            total += 1
            from_id = rel.get("from_id", "")
            to_id = rel.get("to_id", "")

            if from_id and from_id not in all_entity_ids:
                orphan_count += 1
                report.add_error(
                    f"{rel_type}[{i}]: from_id '{from_id}' not found in entities"
                )
            if to_id and to_id not in all_entity_ids:
                orphan_count += 1
                report.add_error(
                    f"{rel_type}[{i}]: to_id '{to_id}' not found in entities"
                )

        report.add_stat(f"{rel_type}_count", total)
        report.add_stat(f"{rel_type}_orphan", orphan_count)

    return report


def deduplicate_entities(entities: dict[str, list[dict]]) -> dict[str, list[dict]]:
    """对每种实体类型的同名实体去重，保留属性最全的记录。

    同名 = name 字段完全相同（精确匹配）。
    合并策略：取所有 name 相同的记录，合并非空属性。
    """
    result = {}
    for etype, entity_list in entities.items():
        by_name = {}
        for entity in entity_list:
            name = entity.get("name", "")
            if not name:
                # Entities without a name keep their own ID
                eid = entity.get("id", f"unknown_{len(by_name)}")
                by_name[eid] = entity
                continue

            if name in by_name:
                # Merge: keep existing, fill gaps from new
                existing = by_name[name]
                for key, val in entity.items():
                    if val and not existing.get(key):
                        existing[key] = val
            else:
                by_name[name] = dict(entity)

        result[etype] = list(by_name.values())

    return result


def generate_quality_report(
    entities: dict[str, list[dict]] | None = None,
    relations: dict[str, list[dict]] | None = None,
) -> dict:
    """生成完整的质量报告。

    若未传入 entities/relations，则尝试从 data/processed/ 加载。
    """
    if entities is None or relations is None:
        processed = __import__("config").Config.PROCESSED_DIR
        if entities is None:
            ent_path = processed / "entities.json"
            if ent_path.exists():
                with open(ent_path, "r", encoding="utf-8") as f:
                    entities = json.load(f)
            else:
                entities = {}
        if relations is None:
            rel_path = processed / "relations.json"
            if rel_path.exists():
                with open(rel_path, "r", encoding="utf-8") as f:
                    relations = json.load(f)
            else:
                relations = {}

    # Run validation
    entity_report = validate_entities(entities or {})
    relation_report = validate_relations(relations or {}, entities or {})

    # Run deduplication stats
    deduped = deduplicate_entities(entities or {})
    dedup_stats = {
        f"{etype}_before_dedup": len(entities.get(etype, []))
        for etype in entities
    }
    dedup_stats.update({
        f"{etype}_after_dedup": len(deduped.get(etype, []))
        for etype in entities
    })

    # Aggregate
    total_entities_before = sum(len(v) for v in (entities or {}).values())
    total_entities_after = sum(len(v) for v in deduped.values())
    total_relations = sum(len(v) for v in (relations or {}).values())

    summary = {
        "entity_validation": {
            "errors": entity_report.errors,
            "warnings": entity_report.warnings,
        },
        "relation_validation": {
            "errors": relation_report.errors,
            "warnings": relation_report.warnings,
        },
        "stats": {
            **entity_report.stats,
            **relation_report.stats,
            **dedup_stats,
            "total_entities_before": total_entities_before,
            "total_entities_after": total_entities_after,
            "total_relations": total_relations,
        },
    }

    # Print summary
    print("=" * 50)
    print("Quality Report")
    print("=" * 50)
    print(f"Entities (before dedup): {total_entities_before}")
    print(f"Entities (after dedup):  {total_entities_after}")
    print(f"Relations:              {total_relations}")
    print(f"Entity errors:          {len(entity_report.errors)}")
    print(f"Entity warnings:        {len(entity_report.warnings)}")
    print(f"Relation errors:        {len(relation_report.errors)}")
    print(f"Relation warnings:      {len(relation_report.warnings)}")
    if entity_report.errors:
        print("\nEntity Errors:")
        for e in entity_report.errors[:5]:
            print(f"  - {e}")
    if relation_report.errors:
        print("\nRelation Errors:")
        for e in relation_report.errors[:5]:
            print(f"  - {e}")

    return summary