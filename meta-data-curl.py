import csv
import json
import requests
import os
import sys
import time
from typing import Dict, List, Any, Optional
from pathlib import Path

# ============================================
# CONFIGURATION - Set your paths and endpoint here
# ============================================
SEQUENCE_CSV = "Input/sequence.csv"           # Path to sequence CSV file
JSON_DIR = "output_tables"              # Directory containing the table JSON files
ENDPOINT_URL = "http://localhost:9999/api/v1/schema/create-and-register"

# Authentication Configuration
BEARER_TOKEN = "eyJhbGciOiJSUzI1NiIsInR5cCIgOiAiSldUIiwia2lkIiA6ICJZM2VULVB1cUlXejNFeXFKbEZ2anJhT25hUWxMLWljc2R3b0pCcUFUTFRrIn0.eyJleHAiOjE3ODM1MzY5NTEsImlhdCI6MTc4MzUzNTE1MSwianRpIjoib25ydHJvOjY0ZTYwZjI2LWMyY2MtNDNkZC1hMzk5LTJiNzYwYzQ0YzgxOCIsImlzcyI6Imh0dHA6Ly9rZXljbG9hazo4MDgwL3JlYWxtcy9wbGF0Zm9ybSIsImF1ZCI6ImFjY291bnQiLCJzdWIiOiIyY2YxNzA3NC1lN2UyLTQzYTYtYTNlMy0yMWEwNDU4MDhkZjciLCJ0eXAiOiJCZWFyZXIiLCJhenAiOiJ1c2VyLWFjY2Vzcy1hcGktY2xpZW50Iiwic2lkIjoiNGFkNzUwYWYtOWJhNS00MDA1LTk0ZmItMzczYjcxOWIzNmM0IiwiYWNyIjoiMSIsImFsbG93ZWQtb3JpZ2lucyI6WyIqIl0sInJlYWxtX2FjY2VzcyI6eyJyb2xlcyI6WyJERVZFTE9QRVIiLCJvZmZsaW5lX2FjY2VzcyIsInVtYV9hdXRob3JpemF0aW9uIiwiZGVmYXVsdC1yb2xlcy1wbGF0Zm9ybSJdfSwicmVzb3VyY2VfYWNjZXNzIjp7ImFjY291bnQiOnsicm9sZXMiOlsibWFuYWdlLWFjY291bnQiLCJtYW5hZ2UtYWNjb3VudC1saW5rcyIsInZpZXctcHJvZmlsZSJdfX0sInNjb3BlIjoicHJvZmlsZSBlbWFpbCIsImVtYWlsX3ZlcmlmaWVkIjpmYWxzZSwibmFtZSI6Impvam8gbGVtd2EiLCJwcmVmZXJyZWRfdXNlcm5hbWUiOiJqb2pvbXIiLCJnaXZlbl9uYW1lIjoiam9qbyIsImZhbWlseV9uYW1lIjoibGVtd2EiLCJlbWFpbCI6Impvam9AdGVzdC5jb20ifQ.XX-NKPjzU5_LYiqfIx3biNiKhzenWpShlmCbjD3c8_QAEXV1Jkbh2JfZD0NOAi6Swd69jWIw7PQsh-fTh_rVnwWbQcWcoZajlgR1xBhp25b4tSpxRzkgVmPSCOZQT_avMsb6-I6FYgAQ-s-5cPToDh5qnUxbKVz2OdBh1JMbfxajmcb0dZ57gPOYPEOytkmKcftDjl02ZmwEKzyTgrAgRxO2xjanlKFQvWaK1ar9eDzypbl4vToUGg2Xtjzb3tFmmQ5ALK2P13-Ks2-baZUHmdBuuX0dk5EVsxUDTyuKb_avCfHNPotKZvyiE5v8eUav3t2T1t2JqXuX9q6Jj8ACRA"  # Set your Bearer token here
# BEARER_TOKEN = os.getenv("API_BEARER_TOKEN", "")  # Alternative: Read from environment variable

HEADERS = {
    "Content-Type": "application/json",
    "Accept": "application/json"
}

# Add Bearer token to headers if provided
if BEARER_TOKEN:
    HEADERS["Authorization"] = f"Bearer {BEARER_TOKEN}"

# Optional settings
VERBOSE = True                          # Print detailed information
DELAY_BETWEEN_REQUESTS = 0.5           # Delay in seconds between requests
TIMEOUT = 30                            # Request timeout in seconds
SAVE_RESULTS = True                     # Save results to JSON file
RESULTS_FILE = "sequence_results.json" # Results output file
# ============================================

class SequenceProcessor:
    def __init__(self, sequence_csv: str, json_dir: str, endpoint: str, headers: Dict[str, str]):
        self.sequence_csv = sequence_csv
        self.json_dir = json_dir
        self.endpoint = endpoint
        self.headers = headers
        self.results = []
        
    def read_sequence(self) -> List[Dict[str, str]]:
        """
        Read the sequence CSV file
        
        Returns:
            List of dictionaries with id and table name
        """
        sequence = []
        try:
            with open(self.sequence_csv, 'r', encoding='utf-8') as file:
                reader = csv.DictReader(file)
                
                # Validate CSV headers
                if 'id' not in reader.fieldnames or 'table' not in reader.fieldnames:
                    print(f"❌ Error: CSV must have 'id' and 'table' columns")
                    print(f"   Found columns: {', '.join(reader.fieldnames)}")
                    sys.exit(1)
                
                for row in reader:
                    # Skip empty rows
                    if not row.get('id') or not row.get('table'):
                        continue
                    
                    sequence.append({
                        'id': int(row['id'].strip()),
                        'table': row['table'].strip()
                    })
            
            # Sort by id
            sequence.sort(key=lambda x: x['id'])
            
            if VERBOSE:
                print(f"📋 Loaded sequence with {len(sequence)} entries:")
                for item in sequence:
                    print(f"   {item['id']}: {item['table']}")
                print()
            
            return sequence
            
        except FileNotFoundError:
            print(f"❌ Error: Sequence CSV file '{self.sequence_csv}' not found!")
            sys.exit(1)
        except Exception as e:
            print(f"❌ Error reading sequence CSV: {str(e)}")
            sys.exit(1)
    
    def load_table_json(self, table_name: str) -> Optional[Dict[str, Any]]:
        """
        Load the JSON file for a given table
        
        Args:
            table_name: Name of the table
            
        Returns:
            JSON data as dictionary or None if not found
        """
        json_file = os.path.join(self.json_dir, f"{table_name}.json")
        
        try:
            with open(json_file, 'r', encoding='utf-8') as file:
                data = json.load(file)
                
                if VERBOSE:
                    print(f"   📄 Loaded: {table_name}.json ({len(json.dumps(data))} bytes)")
                
                return data
                
        except FileNotFoundError:
            print(f"   ⚠️  Warning: JSON file '{json_file}' not found")
            return None
        except json.JSONDecodeError as e:
            print(f"   ⚠️  Warning: Invalid JSON in '{json_file}': {str(e)}")
            return None
        except Exception as e:
            print(f"   ⚠️  Warning: Error reading '{json_file}': {str(e)}")
            return None
    
    def send_to_endpoint(self, table_name: str, json_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Send JSON data to the endpoint
        
        Args:
            table_name: Name of the table
            json_data: JSON payload
            
        Returns:
            Response information dictionary
        """
        result = {
            'table': table_name,
            'success': False,
            'status_code': None,
            'response': None,
            'error': None,
            'payload_size': len(json.dumps(json_data))
        }
        
        try:
            if VERBOSE:
                print(f"   📤 Sending {table_name}...", end=" ")
            
            # Log headers for debugging (excluding sensitive info)
            debug_headers = {k: v for k, v in self.headers.items() if k.lower() != 'authorization'}
            if VERBOSE:
                print(f"\n   🔑 Using headers: {debug_headers}")
                if 'Authorization' in self.headers:
                    auth_preview = self.headers['Authorization'][:20] + "..."
                    print(f"   🔐 Authorization: {auth_preview}")
            
            response = requests.post(
                self.endpoint,
                json=json_data,
                headers=self.headers,
                timeout=TIMEOUT
            )
            
            result['status_code'] = response.status_code
            result['success'] = 200 <= response.status_code < 300
            
            # Try to parse response as JSON
            try:
                result['response'] = response.json()
            except:
                result['response'] = response.text
            
            if VERBOSE:
                if result['success']:
                    print(f"✅ Success (Status: {response.status_code})")
                else:
                    print(f"❌ Failed (Status: {response.status_code})")
                    if response.text:
                        print(f"      Response: {response.text[:200]}...")
            
            return result
            
        except requests.exceptions.ConnectionError:
            error_msg = f"Connection error: Cannot connect to {self.endpoint}"
            result['error'] = error_msg
            if VERBOSE:
                print(f"❌ {error_msg}")
            return result
            
        except requests.exceptions.Timeout:
            error_msg = f"Timeout error: Request exceeded {TIMEOUT} seconds"
            result['error'] = error_msg
            if VERBOSE:
                print(f"❌ {error_msg}")
            return result
            
        except requests.exceptions.RequestException as e:
            error_msg = f"Request error: {str(e)}"
            result['error'] = error_msg
            if VERBOSE:
                print(f"❌ {error_msg}")
            return result
            
        except Exception as e:
            error_msg = f"Unexpected error: {str(e)}"
            result['error'] = error_msg
            if VERBOSE:
                print(f"❌ {error_msg}")
            return result
    
    def process_sequence(self):
        """
        Process the entire sequence
        """
        print("=" * 70)
        print("📤 Sequence Processor - Sending Tables to Endpoint")
        print("=" * 70)
        print(f"Endpoint: {self.endpoint}")
        print(f"Sequence CSV: {self.sequence_csv}")
        print(f"JSON Directory: {self.json_dir}")
        
        # Show authentication status
        if 'Authorization' in self.headers:
            auth_type = self.headers['Authorization'].split()[0] if ' ' in self.headers['Authorization'] else 'Bearer'
            print(f"🔐 Authentication: {auth_type} token configured")
        else:
            print(f"🔓 Authentication: None (no token configured)")
        
        print("=" * 70)
        print()
        
        # Read sequence
        sequence = self.read_sequence()
        
        if not sequence:
            print("⚠️  No entries found in sequence CSV")
            return
        
        print(f"🚀 Starting processing of {len(sequence)} tables in sequence...")
        print("-" * 70)
        
        # Process each table in sequence
        for index, item in enumerate(sequence, 1):
            table_id = item['id']
            table_name = item['table']
            
            print(f"\n📌 [{index}/{len(sequence)}] Processing: {table_name} (ID: {table_id})")
            
            # Load JSON data
            json_data = self.load_table_json(table_name)
            
            if json_data is None:
                result = {
                    'table': table_name,
                    'success': False,
                    'status_code': None,
                    'response': None,
                    'error': f"Failed to load JSON for table '{table_name}'"
                }
                self.results.append(result)
                
                # Still add delay even on error
                if index < len(sequence):
                    time.sleep(DELAY_BETWEEN_REQUESTS)
                continue
            
            # Send to endpoint
            result = self.send_to_endpoint(table_name, json_data)
            self.results.append(result)
            
            # Add delay between requests (except after last one)
            if index < len(sequence):
                time.sleep(DELAY_BETWEEN_REQUESTS)
        
        # Print summary
        self.print_summary()
    
    def print_summary(self):
        """
        Print processing summary
        """
        print("\n" + "=" * 70)
        print("📊 Processing Summary")
        print("=" * 70)
        
        if not self.results:
            print("No results to display")
            return
        
        total = len(self.results)
        successful = sum(1 for r in self.results if r.get('success', False))
        failed = total - successful
        
        print(f"Total Tables: {total}")
        print(f"✅ Successful: {successful}")
        print(f"❌ Failed: {failed}")
        print(f"Success Rate: {(successful/total*100):.1f}%")
        print("-" * 70)
        
        # Print details for failed requests
        if failed > 0:
            print("\n❌ Failed Requests:")
            for result in self.results:
                if not result.get('success', False):
                    status = f"Status: {result.get('status_code', 'N/A')}"
                    error = result.get('error', 'Unknown error')
                    print(f"   • {result['table']}: {status} - {error}")
        
        # Print details for successful requests
        if successful > 0:
            print("\n✅ Successful Requests:")
            for result in self.results:
                if result.get('success', False):
                    status = f"Status: {result['status_code']}"
                    size = f"Size: {result.get('payload_size', 0)} bytes"
                    print(f"   • {result['table']}: {status}, {size}")
        
        print("\n" + "=" * 70)
    
    def save_results(self, output_file: str = "sequence_results.json"):
        """
        Save the results to a JSON file
        
        Args:
            output_file: Output file path
        """
        try:
            with open(output_file, 'w', encoding='utf-8') as f:
                json.dump({
                    'timestamp': time.strftime('%Y-%m-%d %H:%M:%S'),
                    'endpoint': self.endpoint,
                    'total_requests': len(self.results),
                    'successful': sum(1 for r in self.results if r.get('success', False)),
                    'failed': sum(1 for r in self.results if not r.get('success', False)),
                    'results': self.results
                }, f, indent=2)
            
            if VERBOSE:
                print(f"💾 Results saved to: {output_file}")
                
        except Exception as e:
            print(f"⚠️  Warning: Could not save results: {str(e)}")


def main():
    """Main function"""
    # Check if sequence CSV exists
    if not os.path.exists(SEQUENCE_CSV):
        print(f"❌ Error: Sequence CSV file '{SEQUENCE_CSV}' not found!")
        print("\nPlease make sure:")
        print(f"  1. The file '{SEQUENCE_CSV}' exists in the current directory")
        print("  2. Or update the SEQUENCE_CSV variable with the correct path")
        sys.exit(1)
    
    # Check if JSON directory exists
    if not os.path.exists(JSON_DIR):
        print(f"❌ Error: JSON directory '{JSON_DIR}' not found!")
        print("\nPlease make sure:")
        print(f"  1. The directory '{JSON_DIR}' exists")
        print("  2. Or update the JSON_DIR variable with the correct path")
        sys.exit(1)
    
    # Create processor and run
    processor = SequenceProcessor(SEQUENCE_CSV, JSON_DIR, ENDPOINT_URL, HEADERS)
    processor.process_sequence()
    
    # Save results (optional)
    if SAVE_RESULTS:
        processor.save_results(RESULTS_FILE)


if __name__ == "__main__":
    main()