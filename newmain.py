import tabula
import pandas as pd
import plotly.express as px
import json
import os
import streamlit as st
import re

st.set_page_config(page_title="Finance Tracker App", page_icon="💵", layout="wide")

category_file = "categories.json"

if "categories" not in st.session_state:
    st.session_state.categories = {
        "Uncategorized": []
    }

if os.path.exists(category_file):
    with open(category_file, "r") as f:
        st.session_state.categories = json.load(f)

def save_categories():
    with open(category_file, "w") as f:
        json.dump(st.session_state.categories, f)

def extract_display_details(details):
    details = details.strip().lower()
    tokens = details.split("/")
    for token in tokens:
        token = token.strip()
        if "@" in token:
            return token.split("@")[0]
    for token in reversed(tokens):
        if token and not token.isnumeric() and len(token) > 3:
            return token
    return details[:30]  # fallback preview

def categorize_transactions(df):
    df["Category"] = "Uncategorized"
    for category, keywords in st.session_state.categories.items():
        if category == "Uncategorized" or not keywords:
            continue
        for idx, row in df.iterrows():
            details = row["Details"].lower()
            for keyword in keywords:
                if keyword.lower().strip() in details:
                    df.at[idx, "Category"] = category
                    break
    return df

def load_pdf(pdf_file):
    try:
        # Extract all tables from PDF
        dfs = tabula.read_pdf(pdf_file, pages='all', multiple_tables=True)

        # Define expected column names for matching
        expected_columns = ['SI', 'Date', 'Particulars', 'Chq Num', 'Withdrawal', 'Deposit', 'Balance']
        matching_tables = []

        for df in dfs:
            if df.shape[1] == 7:
                col_names = list(df.columns)
                if all(any(col.lower() in str(h).lower() for h in col_names) for col in expected_columns):
                    df.columns = expected_columns
                    matching_tables.append(df)

        if not matching_tables:
            st.error("❌ No recognizable table found in the PDF.")
            return None

        full_table = pd.concat(matching_tables, ignore_index=True)

        # Clean and process columns
        full_table['Date'] = pd.to_datetime(full_table['Date'], errors='coerce')

        # Clean numeric fields (removing commas before conversion)
        full_table['Withdrawal'] = pd.to_numeric(full_table['Withdrawal'].astype(str).str.replace(",", "", regex=False), errors='coerce')
        full_table['Deposit'] = pd.to_numeric(full_table['Deposit'].astype(str).str.replace(",", "", regex=False), errors='coerce')

        # Calculate Amount
        full_table['Amount'] = full_table['Deposit'].fillna(0) - full_table['Withdrawal'].fillna(0)
        full_table['Details'] = full_table['Particulars'].astype(str)
        full_table['Debit/Credit'] = "Debit"
        full_table.loc[full_table['Deposit'].notna(), 'Debit/Credit'] = "Credit"

        full_table = full_table[["Date", "Details", "Amount", "Debit/Credit"]]
        full_table["DisplayDetails"] = full_table["Details"].apply(extract_display_details)

        return categorize_transactions(full_table)

    except Exception as e:
        st.error(f"Error processing PDF file: {str(e)}")
        return None


def load_csv(csv_file):
    try:
        df = pd.read_csv(csv_file)
        df.columns = [col.strip() for col in df.columns]

        if "Withdrawal" in df.columns and "Deposit" in df.columns:
            # Convert Date
            df["Date"] = pd.to_datetime(df["Date"], format="%d-%m-%Y", errors="coerce")
            df = df[df["Date"].notna()]

            df["Details"] = df["Particulars"].astype(str)

            # Clean and convert Withdrawal/Deposit to float safely
            df["Withdrawal"] = pd.to_numeric(df["Withdrawal"].astype(str).str.replace(",", ""), errors="coerce")
            df["Deposit"] = pd.to_numeric(df["Deposit"].astype(str).str.replace(",", ""), errors="coerce")

            # Calculate Amount and Debit/Credit
            df["Amount"] = df["Withdrawal"].fillna(0)
            df["Debit/Credit"] = "Debit"
            df.loc[df["Deposit"].notna(), "Amount"] = df["Deposit"]
            df.loc[df["Deposit"].notna(), "Debit/Credit"] = "Credit"

            df = df[["Date", "Details", "Amount", "Debit/Credit"]]
            df["DisplayDetails"] = df["Details"].apply(extract_display_details)

            return categorize_transactions(df)
        else:
            st.error("❌ CSV format not recognized. Make sure it includes 'Withdrawal' and 'Deposit' columns.")
            return None
    except Exception as e:
        st.error(f"❌ Error processing file: {str(e)}")
        return None

def add_keyword_to_category(category, details):
    details = details.strip().lower()
    keyword = None
    tokens = details.split("/")
    for token in tokens:
        token = token.strip()
        if "@" in token:
            keyword = token.split("@")[0]
            break
    if not keyword:
        for token in reversed(tokens):
            if token and not token.isnumeric() and len(token) > 3:
                keyword = token
                break
    if not keyword:
        return False
    if keyword not in st.session_state.categories[category]:
        st.session_state.categories[category].append(keyword)
        save_categories()
        return True
    return False

def main():
    st.title("💵 Finance Tracker App")
    uploaded_file = st.file_uploader("Upload your transaction file (CSV or PDF)", type=["csv", "pdf"])

    if uploaded_file is not None:
        if uploaded_file.type == "application/pdf":
            st.write("Processing PDF file...")
            df = load_pdf(uploaded_file)
        elif uploaded_file.type == "text/csv":
            st.write("Processing CSV file...")
            df = load_csv(uploaded_file)
        
        if df is not None:
            debits_df = df[df["Debit/Credit"] == "Debit"].copy()
            credits_df = df[df["Debit/Credit"] == "Credit"].copy()
            st.session_state.debits_df = debits_df.copy()

            tab1, tab2 = st.tabs(["💸 Expenses (Debits)", "💰 Payments (Credits)"])

            with tab1:
                new_category = st.text_input("New Category Name")
                add_button = st.button("Add Category")

                if add_button and new_category:
                    if new_category not in st.session_state.categories:
                        st.session_state.categories[new_category] = []
                        save_categories()
                        st.rerun()

                st.subheader("🧾 Your Expenses")

                # 🔍 Search filter for debits
                debit_search = st.text_input("Search Expense Details")
                filtered_debits_df = st.session_state.debits_df.copy()

                if debit_search:
                    filtered_debits_df = filtered_debits_df[
                        filtered_debits_df["DisplayDetails"].str.contains(debit_search, case=False, na=False)
                    ]

                display_df = filtered_debits_df[["Date", "DisplayDetails", "Amount", "Category"]].reset_index()
                edited_df = st.data_editor(
                    display_df,
                    column_config={
                        "Date": st.column_config.DateColumn("Date", format="DD/MM/YYYY"),
                        "DisplayDetails": st.column_config.TextColumn("Details"),
                        "Amount": st.column_config.NumberColumn("Amount", format="%.2f INR"),
                        "Category": st.column_config.SelectboxColumn(
                            "Category", options=list(st.session_state.categories.keys())
                        )
                    },
                    hide_index=True,
                    use_container_width=True,
                    key="category_editor"
                )

                save_button = st.button("Apply Changes", type="primary")

                if save_button:
                    changes_made = False
                    for _, row in edited_df.iterrows():
                        original_idx = row["index"]
                        new_category = row["Category"]
                        if new_category == st.session_state.debits_df.at[original_idx, "Category"]:
                            continue
                        details = st.session_state.debits_df.at[original_idx, "Details"]
                        st.session_state.debits_df.at[original_idx, "Category"] = new_category
                        added = add_keyword_to_category(new_category, details)
                        if added:
                            changes_made = True

                    if changes_made:
                        st.session_state.debits_df = categorize_transactions(st.session_state.debits_df)

                st.subheader("📊 Expense Summary")

                category_totals = st.session_state.debits_df.groupby("Category")["Amount"].sum().reset_index()
                category_totals = category_totals.sort_values("Amount", ascending=False)

                st.dataframe(
                    category_totals,
                    column_config={
                        "Amount": st.column_config.NumberColumn("Amount", format="%.2f INR")
                    },
                    use_container_width=True,
                    hide_index=True
                )

               # 🔢 Summary values
                total_deposits = df[df["Debit/Credit"] == "Credit"]["Amount"].sum()
                total_withdrawals = df[df["Debit/Credit"] == "Debit"]["Amount"].sum()
                net_balance = total_deposits - total_withdrawals

                # 🧾 Display in columns with more space between them
                col1, col2, col3 = st.columns([2, 2, 2], gap="large")

                with col1:
                    st.metric("Total Deposits", f"₹ {total_deposits:,.2f}")

                with col2:
                    st.metric("Total Withdrawals", f"₹ {total_withdrawals:,.2f}")

                with col3:
                    st.metric("Net Balance", f"₹ {net_balance:,.2f}")



                fig = px.pie(
                    category_totals,
                    values="Amount",
                    names="Category",
                    title="Expenses by Category"
                )
                st.plotly_chart(fig, use_container_width=True)


            with tab2:
                st.subheader("💳 Payments Summary")
                credit_search = st.text_input("Search Payment Details")
                filtered_credits_df = credits_df.copy()

                if credit_search:
                    filtered_credits_df = filtered_credits_df[
                        filtered_credits_df["DisplayDetails"].str.contains(credit_search, case=False, na=False)
                    ]

                total_payments = filtered_credits_df["Amount"].sum()
                st.metric("Total Payments", f"{total_payments:,.2f} INR")
                st.dataframe(
                    filtered_credits_df[["Date", "DisplayDetails", "Amount"]],
                    column_config={
                        "Date": st.column_config.DateColumn("Date", format="DD/MM/YYYY"),
                        "DisplayDetails": st.column_config.TextColumn("Details"),
                        "Amount": st.column_config.NumberColumn("Amount", format="%.2f INR")
                    },
                    use_container_width=True,
                    hide_index=True
                )


main()
