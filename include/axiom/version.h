#pragma once
// Public version identifiers for the RuleDSL SDK.

#include "axiom/export.h"

// AXIOM_VERSION_* is the SDK/product version.
#define AXIOM_VERSION_MAJOR 1
#define AXIOM_VERSION_MINOR 1
#define AXIOM_VERSION_PATCH 1
#define AXIOM_VERSION_STRING "1.1.1"

// Default source profile. The optional exact comparison profile uses language 0.10 (AXBC4).
#define AXIOM_RULEDSL_LANGUAGE_VERSION_MAJOR 0
#define AXIOM_RULEDSL_LANGUAGE_VERSION_MINOR 9
#define AXIOM_RULEDSL_LANGUAGE_VERSION_PATCH 0
#define AXIOM_RULEDSL_LANGUAGE_VERSION_STRING "0.9"

#ifdef __cplusplus
extern "C" {
#endif

/// Return the AXIOM SDK version string for diagnostics.
static inline const char* axiom_version_string(void)
{
    return AXIOM_VERSION_STRING;
}

/// Return the default RuleDSL source language version string.
static inline const char* axiom_ruledsl_language_version_string(void)
{
    return AXIOM_RULEDSL_LANGUAGE_VERSION_STRING;
}

#ifdef __cplusplus
}
#endif
