---
title: "Time Monitoring"
sidebar_position: 29
---

# Time Monitoring

The system allows users to enable and track time monitoring for each step in a workflow. This is done by activating the time monitoring feature and setting a fixed time limit using a working hours unit.

## Setting Up Working Hours

"Working Hours" are used as the reference unit to calculate time in the Time Monitoring feature.

### How to Set Up a Working Hours Unit:

- Go to the core entity called **"Working Hours"**.  
- Click the button to **create a new entry**.  
- Fill in the following fields:  
  - **Name:** A multi-language text field to name the entry. This is required.  
  - **Working Days:** You can add more than one workday. For each day, fill in:  
    - **Day:** Choose one day of the week (Sunday, Monday, etc.).  
    - **Start Time:** The start time of the workday.  
    - **End Time:** The end time of the workday.  

**Note:** You can add multiple entries to cover different schedules (e.g., for different departments or branches).

## Steps to Enable Time Monitoring

To enable time monitoring on a specific step in a workflow:

- Go to the entity that contains the workflow.  
- Open the **Workflow** tab in the entity’s settings.  
- Create a new step or edit an existing one.  
- Enable the **"Time Monitoring"** option.  
- When you enable it, fill in the following fields:  
  - **Monitoring Unit:** Choose one of the previously created working hours units. This will be used to calculate the allowed time. (Required)  
  - **Unit:** Choose whether the time limit will be in minutes or hours. (Required)  
  - **Value:** Set the time value based on the chosen unit.  
- Save your changes.

## How to Define a Time Monitoring Reaction

After setting up time monitoring in the workflow:

- Go to the **Reactions** tab in the entity settings.  
- Scroll to the **Time Monitoring** section.  
- When you add a new entry, a pop-up will ask for the following details:  
  - **Reaction Name**  
  - **Event:** Choose "When time limit is exceeded".  
  - **Step:** Select the step where this reaction should be applied.  
  - You’ll also need to provide:  
    - **Wait For:** How long the system should wait before triggering the reaction (in seconds).  
    - **Repeat Every:** How often to repeat the reaction (in seconds).  
    - **Stop After:** How many times to repeat before stopping.  
  - Choose the **Action** to be done when the reaction is triggered.

## How the System Works After Enabling Time Monitoring

- Once time monitoring is enabled for a step, the system works automatically like this:

  - When a task reaches the step, the system records the exact time it arrived.  
  - It starts counting the time based on the selected unit.  
  - It checks if any action was taken to move the task out of the step within the time limit.  
  - If the time is exceeded without any action:  
    - The system records it as a "time exceeded" event in the **entry history**.
