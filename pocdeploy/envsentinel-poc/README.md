# EnvSentinel — PoC

```
 upload file ──► S3 bucket ──► EventBridge rule ──► Lambda (regex scan) ──► CloudWatch Logs
                               (only .env/.py/.json/…)                       LEAK / CLEAN
```

## What it does (the 30-second version, for anyone on the team)

1. Someone uploads a file to our **S3 bucket**. S3 is just cloud storage.
2. S3 reports "a new file arrived" to **EventBridge**, which is AWS's event router.
3. Our **EventBridge rule** looks at the filename. It only passes on files that can contain
   secrets (`.env`, `.py`, `.json`, `.yml`, `.pem`, …) and ignores the rest (images, PDFs).
4. The rule starts our **Lambda**, which is a small function that runs only when it's called.
   The Lambda reads the file and checks it against a list of patterns (regex) for known secret
   formats: AWS keys, GitHub tokens, private keys, passwords and so on.
5. The result is written to **CloudWatch Logs**: `LEAK DETECTED` with each finding (line number
   + type, secret value masked) or `CLEAN`.

**Not in the PoC yet (planned):** SNS alerts (email/Slack when a leak is found), the AI part
(cuts false positives and catches secrets regex can't), and a findings database.

## Files

| File | What |
|---|---|
| `template.yaml` | The whole PoC as one CloudFormation stack (bucket, rule, Lambda, permissions). The Lambda code is inside it. |
| `samples/leaky.env` | Fake credentials, should trigger LEAK |
| `samples/clean.env` | Should come back CLEAN |
| `test_local.py` | Runs the Lambda code locally on the samples, no AWS needed |

## Deploy (≈2 min)

Requires the AWS CLI set up with credentials (`aws configure`, or Learner Lab → AWS Details → copy creds into `~/.aws/credentials`).

```bash
# Normal AWS account:
aws cloudformation deploy --template-file template.yaml \
  --stack-name envsentinel-poc --capabilities CAPABILITY_IAM

# AWS Academy Learner Lab (can't create IAM roles, so reuse LabRole):
aws cloudformation deploy --template-file template.yaml \
  --stack-name envsentinel-poc --capabilities CAPABILITY_IAM \
  --parameter-overrides ExistingRoleArn=$(aws iam get-role --role-name LabRole --query Role.Arn --output text)

# Grab the names
BUCKET=$(aws cloudformation describe-stacks --stack-name envsentinel-poc \
  --query "Stacks[0].Outputs[?OutputKey=='BucketName'].OutputValue" --output text)
LOGS=$(aws cloudformation describe-stacks --stack-name envsentinel-poc \
  --query "Stacks[0].Outputs[?OutputKey=='LogGroup'].OutputValue" --output text)
```

## Live demo

Terminal 1, watch the scanner:
```bash
aws logs tail "$LOGS" --follow --format short
```

Terminal 2, upload:
```bash
aws s3 cp samples/leaky.env s3://$BUCKET/      # → LEAK DETECTED, 5 findings
aws s3 cp samples/clean.env s3://$BUCKET/      # → CLEAN
aws s3 cp some-photo.jpg  s3://$BUCKET/        # → nothing (rule filters it out)
```
Results appear about 5–15 seconds after an upload. The first run is slower (cold start).
You can do the same in the console: S3 → Upload, then Lambda → Monitor → View CloudWatch logs.

## Tear down (do this after the presentation)

```bash
aws s3 rm s3://$BUCKET --recursive
aws cloudformation delete-stack --stack-name envsentinel-poc
```
The bucket has to be empty before the stack can be deleted.

## Known PoC limits

- Files over 1 MB are skipped.
- Pure regex, so expect false positives (e.g. `password=changeme_placeholder`) and misses
  (secrets with no recognizable format). Fixing both is the AI stage's job.
- One token can match two rules (a GitHub token also matches "generic secret").
