# Guide for employees

## Before you start

Under **My account**, create your security keys and choose a passphrase. A backup file is downloaded. Keep it safe: you need it on a new computer, and nobody can recover your passphrase. Without keys, nobody can send you data.

## Learn first: Practice

Open **Practice** in the menu. You need no keys or project, and you can try every layer, not only your own.

| Layer | Examples | You learn to |
|---|---|---|
| Bronze | Shop orders, Weather sensors | Spot copies, hidden blanks, nested fields and faulty values |
| Silver | Messy house sales, Customer list | Compare ways to handle outliers and gaps, check values, hide personal details |
| Gold | House prices, Customers who leave | Choose columns for linear and logistic regression, and find columns that give away the answer |

Each example has 5 to 8 experiments. Try one yourself, or choose **Do it for me** and look at the before and after charts. Then undo it and try another way. Finished experiments are ticked and remembered in your browser. The data is made up, and nothing you do reaches a project or the blockchain.

## Opening data

1. You get an email with a key file when data is ready.
2. Open the project, choose **Unlock**, enter your passphrase and pick the key file.
3. Look at the data, then **Accept** it or **Send back** with a reason.
4. Choose **Lock** when you finish. Steps you have not saved as a result are lost then, and after an hour without use.

Lost the key file, or think someone else has it? Use **Key problem**.

## Bronze

Choose **Bring in raw data** and upload a file or pick one from S3. It is encrypted at once, and the Silver team gets the key files. Your manager can also schedule this. The **Imports** tab shows what came in.

## Silver

- **Clean:** start with the suggested fixes. **Look** shows what a fix would do. For any filter, **Preview** shows before and after charts, changed rows and the pandas code. Every step can be undone.
- **Explore:** draw charts. Keep the useful ones side by side.
- **Notebook:** write Python with `df`. Any table result can be switched to a chart. `save(df)` adds your result as the next step.
- **Recipes:** save your steps and use them on the next file.

Handle outliers before filling gaps with the mean, because one extreme value shifts it.

Files marked **Automatic import** may come with a recipe. Its steps are applied when you unlock the file. Check them in the Steps list, and undo any that do not fit. If a step could not be used, a message says why.

If your manager has set **quality rules**, the Clean tab shows which ones your data meets, updated after every step. A result that breaks a rule cannot be saved.

**Save result** offers two kinds:

| Business Ready | Gold Layer |
|---|---|
| Clean data for clients and analytics. You can ask to export it | Goes to the Gold team, encrypted with a new key |

## Gold

1. In **Choose features**, pick what you want to predict. EnhanceX says whether linear or logistic regression fits.
2. **Suggest column sets** compares several methods and scores each set on rows it kept aside. It leaves out columns that seem to give away the answer.
3. **Use this set**, give it a name and tag, and save. Or select columns in the notebook, call `save(df)`, then use **Save result** with your own tag.
4. On the project page, choose **Export** and ask your manager for approval.

Scores are a guide, not a guarantee.
