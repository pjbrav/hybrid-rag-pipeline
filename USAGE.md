# Using ZIP Uploads and Credit Monitoring

## Upload papers or an archive

Use **Add papers** in the Gradio UI to select individual PDF, TXT, Markdown, Python, JavaScript, or Jupyter Notebook files. You can also upload a ZIP archive containing a mix of those files.

The importer:

1. validates each archive member before extracting it;
2. rejects path-traversal entries and members larger than the configured limit;
3. indexes only `.pdf`, `.txt`, `.md`, `.py`, `.js`, and `.ipynb` files;
4. automatically classifies each accepted file into its best domain partition;
5. ignores byte-identical duplicates using a SHA-256 content hash; and
6. shows indexed, duplicate, skipped, and failed filenames in the upload result.

Unsupported files such as `.exe`, `.jpg`, `.winmd`, nested ZIP files, and hidden archive metadata are skipped automatically. The defaults limit a ZIP to 250 files and each member to 25 MB. Adjust `MAX_ZIP_FILES` and `MAX_ZIP_MEMBER_BYTES` only if your deployment has appropriate disk and resource limits.

## Set and read credits

Each provider has four relevant settings:

```text
CLAUDE_CREDITS_USD=5.67
CLAUDE_CREDITS_TOKENS=1234567
CLAUDE_INPUT_PRICE=0.80
CLAUDE_OUTPUT_PRICE=2.40
```

- `*_CREDITS_USD` and `*_CREDITS_TOKENS` are your starting balances.
- `*_INPUT_PRICE` and `*_OUTPUT_PRICE` are USD per one million tokens.
- The dashboard shows remaining USD and tokens, and the accumulated amount used.
- The `usage` table stores each successful call’s provider, model, input tokens, output tokens, cost, and timestamp.

An API request is allowed only when the remaining USD and remaining token balance can cover its estimated prompt plus maximum output. If the selected provider cannot run, v22 tries the next configured provider. If none can run, it uses local evidence extraction and places the reason in **Generation usage**.

The comparison screen runs Hybrid RAG, Standard RAG, and Direct AI, so it can make up to three provider calls. Each successful call is independently displayed and charged. Use the credit panel before running large comparisons.

## Resetting usage for a new budget period

Usage and the first configured starting balance are intentionally persistent. To begin a new accounting period, back up the database, set the new balances in `.env`, then delete the relevant provider's `usage` and `credit_accounts` rows. v22 will seed the new balance at its next credit check.

SQLite:

```sql
DELETE FROM usage;
DELETE FROM credit_accounts;
```

PostgreSQL:

```sql
DELETE FROM usage;
DELETE FROM credit_accounts;
```

Do this only when you deliberately reset the account period; it removes the locally recorded usage history but does not change provider-side billing.
