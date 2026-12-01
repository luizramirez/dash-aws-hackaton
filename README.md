# Family photos

A photo album for a family. The app learns each family member's face from a few photos. When a new photo is uploaded, it suggests who is in it. A family member confirms the tag. A Strands agent writes a short caption for each tagged photo.

**Live demo:** https://main.dyde0897egx75.amplifyapp.com (sign in with an allowed Google account)

## Demo (about two minutes)

1. Sign in with Google.
2. Under **Teach the app a family member**, pick a member, choose a photo of only that person, and click **Teach**. Repeat five to seven times for each member.
3. Under **Find who is in a new photo**, choose a group photo and click **Find people**. The app lists who it thinks is there, with a match score.
4. Tap the people who are in the photo. The app saves the tag and shows a caption.

The app suggests and a person decides. Nothing is tagged without a tap.

## What is built

- **Face learning:** each member's photos are added to an Amazon Rekognition face collection. Photos with more than one face are refused, so the app never learns the wrong person.
- **Finding people:** every face in a new photo is cropped and searched on its own.
- **Captions:** after a tag is confirmed, a Strands agent writes one short caption. It names the member, and the season in November, December, and January. It does not look at the photo.
- **Learning from tags:** a confirmed tag on a single-person photo also teaches the face model.
- **Agent endpoint:** an open-question route (`POST /api/assistant`) backed by a Strands agent with tools. It has no screen yet.


## Status

- **Tested:** 27 unit tests pass. They use fake AWS services.
- **Deployed:** the backend, the API, the photo bucket, the database, the sign-in client, and the website on AWS Amplify.
- **Checked live:** the website loads, the sign-in works, the API rejects requests without a valid sign-in, uploads reach S3 and DynamoDB, and teaching a member works.
- **Not yet deployed:** the closest-match fix for Find. The code has it. The Terraform apply is still needed.
- **Not built:** a chat screen for the agent, birthday milestones, holiday background images (Amazon Nova Canvas), and sorting photos by tag.

## Layout

```
agent/   Python backend: face logic, Strands agents, Lambda handler, tests
infra/   Terraform: S3, DynamoDB, API Gateway, Lambda, Amplify, Cognito client
web/     Next.js site (static export) for Amplify
```

## Setup

You need Python 3.12, Node.js, Terraform 1.6 or newer, and AWS credentials for the target account.

1. **Backend tests:**
   ```sh
   cd agent
   python3 -m venv .venv && ./.venv/bin/pip install -r requirements.txt
   ./.venv/bin/python -m pytest -q
   ```
2. **Lambda package:** `agent/scripts/build_lambda.sh` writes `agent/dist/api.zip`.
3. **Infrastructure:** `cd infra && terraform init && terraform apply`. Set the shared Cognito pool ID in `infra/variables_cors.tf` if it differs.
4. **Website:** `cd web && npm install`, then run `AWS_PROFILE=<profile> ../agent/.venv/bin/python scripts/deploy_web.py`. The script reads the API and sign-in values from Terraform, builds the site, and uploads it to Amplify. It needs boto3, which is in the agent virtual environment.

## Settings you can change

| Setting | Where | Default |
|---|---|---|
| Family members | `family_members` in Terraform; `FAMILY_MEMBERS` in the Lambda | boy, girl, mom, dad |
| Face collection name | `face_collection_id` in Terraform | family-photos-faces |
| Model | `model_id` in Terraform | us.anthropic.claude-sonnet-5 |
| Region | `region` in Terraform | us-east-1 |

The website has its own list of member labels in `web/pages/index.js`. Change it when the family list changes.

## Known limits

- Photos with two or more faces are refused for teaching. Use one person per photo.
- The caption is written from the member's name, the season, and the date. It does not look at the photo.
- The face model learns from confirmed tags, so a wrong tap teaches a wrong face. The tag screen asks the family to decide first.
- Sign-in uses a shared Cognito user pool. Only the emails on its allowlist can sign in.
- The state file in `infra/` is local. Move it to a remote backend before sharing the project.
