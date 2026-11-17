'use strict';
// Keep the existing test command valid after the release removed PassKeys.
// Historical verification behavior is no longer Mint's acceptance contract.
require('./test_mint_no_passkeys');
require('./test_mint_destroy_input_guards_v1');
