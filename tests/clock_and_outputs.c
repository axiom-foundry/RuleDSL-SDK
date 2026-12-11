/* Public C client compiled against each unpacked SDK candidate. */
#include <stdio.h>
#include "axiom/ruledsl_c.h"

#define REQUIRE(expr) do { \
    if (!(expr)) { fprintf(stderr, "Failed at line %d: %s\n", __LINE__, #expr); return 1; } \
} while (0)

int main(void)
{
    char error[256] = {0};
    AXCompiler *compiler = ax_compiler_create();
    REQUIRE(compiler && ax_compiler_build(compiler, error, sizeof error));
    const char *rules[] = {
        "rule late { when now_utc_ms > 1000; then score = 95, review; }"
        "rule fallback { when true; then allow; }",
        "exact_comparisons; rule late { when now_utc_ms > 1000; then score = 95, review; }"
        "rule fallback { when true; then allow; }"
    };
    for (unsigned i = 0; i < sizeof rules / sizeof rules[0]; ++i) {
        AXBytecode code = {0};
        AXDecision result = AX_DECISION_INIT;
        AXEvalOptions options = AX_EVAL_OPTIONS_INIT;
        AXField inputs[2] = {0};
        inputs[0].name = AX_FIELD_NOW_UTC_MS;
        inputs[0].value.type = AX_VALUE_NUMBER;
        inputs[0].value.number = 1001;
        inputs[1] = inputs[0];
        REQUIRE(ax_compile_to_bytecode(compiler, rules[i], &code, error, sizeof error));
        REQUIRE(ax_eval_bytecode(compiler, &code, inputs, 1, &options, &result, error, sizeof error) == AX_ERR_OK);
        REQUIRE(result.matched && result.action_type == AX_ACTION_REVIEW);
        REQUIRE(ax_eval_output_field_count(compiler) == 1);
        REQUIRE(ax_eval_bytecode(compiler, &code, inputs, 2, &options, &result, error, sizeof error) == AX_ERR_DUPLICATE_FIELD);
        REQUIRE(ax_eval_output_field_count(compiler) == 0);
        inputs[1].value.type = AX_VALUE_STRING;
        inputs[1].value.text = "1001";
        REQUIRE(ax_eval_bytecode(compiler, &code, inputs + 1, 1, &options, &result, error, sizeof error) == AX_ERR_NOW_UTC_MS_NOT_NUMBER);
        REQUIRE(ax_eval_bytecode(compiler, &code, NULL, 0, &options, &result, error, sizeof error) == AX_ERR_MISSING_NOW_UTC_MS);
        inputs[0].value.number = 1000;
        REQUIRE(ax_eval_bytecode(compiler, &code, inputs, 1, &options, &result, error, sizeof error) == AX_ERR_OK);
        REQUIRE(result.matched && result.action_type == AX_ACTION_ALLOW);
        REQUIRE(ax_eval_output_field_count(compiler) == 0);
        ax_decision_reset(&result);
        ax_bytecode_free(&code);
    }
    ax_compiler_destroy(compiler);
    puts("Clock and assigned output checks passed for both profiles");
    return 0;
}
