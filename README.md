

# FafaLingo: Serverless Language Translation on AWS with Terraform

**Author:** Margaret Fafa Amanfu

## 📌 Project Overview

FafaLingo is a **serverless Infrastructure-as-Code (IaC) solution** built with Terraform to automate **real-time and batch language translation** using:

* **AWS Translate** for NLP/translation
* **AWS Lambda** with Python (Boto3) for processing requests
* **Amazon S3** for input and output storage
* **CloudWatch** for monitoring logs
* **API Gateway** for real-time access

The solution is fully automated, scalable, and designed to run under the AWS Free Tier.

---

## 🎯 Objectives

* Provision infrastructure with **Terraform (IaC)**.
* Enable **real-time or batch translation** requests.
* Store requests and results securely in **Amazon S3**.
* Automate translation logic via **AWS Lambda**.
* Ensure **logging, monitoring, and lifecycle management** for cost-efficiency.

---

## ⚙️ Project Structure

```
/terraform
  ├── main.tf            # Main Terraform configuration
  ├── variables.tf       # Input variables with validation
  ├── terraform.tfvars   # Variable values for deployment
  ├── outputs.tf         # Output values & CLI commands
  └── index.py           # Python Lambda handler
```

---

## 🚀 Deployment Instructions

### 1. Initialize Terraform

```bash
terraform init
```

### 2. Validate the Configuration

```bash
terraform validate
```

### 3. Preview Changes

```bash
terraform plan
```

### 4. Deploy Infrastructure

```bash
terraform apply
```

---

## 🧪 Usage Guide

After `terraform apply`, Terraform prints useful **output commands**.

### 1. Upload a Translation Request

Prepare a JSON file:

```json
{
  "text": "Hello, how are you?",
  "source_lang": "en",
  "target_lang": "fr"
}
```

Upload to S3:

```bash
$(terraform output -raw upload_sample_command)
```

---

### 2. Verify Translation Results

List translated files:

```bash
$(terraform output -raw list_results_command)
```

Download a specific result:

```bash
aws s3 cp s3://<response-bucket-name>/translated/[filename] ./result.json
```

---

### 3. Monitor Logs

Stream Lambda logs in real time:

```bash
$(terraform output -raw view_logs_command)
```

---

### 4. Test Lambda Directly

Invoke Lambda without S3:

```bash
$(terraform output -raw lambda_test_command)
```

---

## 🔐 Security & Cost Controls

* **IAM Role** grants least privilege to Lambda.
* **S3 versioning & lifecycle rules** ensure data retention and cost savings.
* **CloudWatch log retention** is configurable.

---

## ✅ Verification

* Confirm S3 input files trigger translation.
* Verify translated output appears in the **response bucket**.
* Check **CloudWatch logs** for Lambda execution details.
* Test **API Gateway endpoint** for real-time translation.

---

## 📌 Future Enhancements

* Add DynamoDB for storing request/response metadata.
* Support multiple concurrent translations.
* Deploy via CI/CD pipeline with GitHub Actions.

---

👉 This README ensures anyone (even a beginner) can **understand, deploy, and test** your capstone project.

---

Would you like me to also **add a diagram (AWS architecture flow)** to this README so it visually explains how requests flow from S3/API Gateway → Lambda → Translate → S3?
