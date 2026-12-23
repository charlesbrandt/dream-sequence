"""Maya1's prompt layout and the unpacking of its audio tokens into SNAC codes."""

CODE_START_TOKEN_ID = 128257
CODE_END_TOKEN_ID = 128258
CODE_TOKEN_OFFSET = 128266
SNAC_MIN_ID = 128266
SNAC_MAX_ID = 156937
SOH_ID = 128259
EOH_ID = 128260
SOA_ID = 128261
EOT_ID = 128009


def build_prompt(tokenizer, description, text):
    soh, eoh, soa, sos, eot = (tokenizer.decode([i]) for i in (SOH_ID, EOH_ID, SOA_ID, CODE_START_TOKEN_ID, EOT_ID))
    return soh + tokenizer.bos_token + f'<description="{description}"> {text}' + eot + eoh + soa + sos


def extract_snac_codes(token_ids):
    end = token_ids.index(CODE_END_TOKEN_ID) if CODE_END_TOKEN_ID in token_ids else len(token_ids)
    return [t for t in token_ids[:end] if SNAC_MIN_ID <= t <= SNAC_MAX_ID]


def unpack_snac_from_7(tokens):
    """Seven tokens a frame into SNAC's three levels (1, 2 and 4 codes a frame)."""
    levels = [[], [], []]
    for i in range(len(tokens) // 7):
        s = [(t - CODE_TOKEN_OFFSET) % 4096 for t in tokens[i * 7:(i + 1) * 7]]
        levels[0].append(s[0])
        levels[1] += [s[1], s[4]]
        levels[2] += [s[2], s[3], s[5], s[6]]
    return levels
