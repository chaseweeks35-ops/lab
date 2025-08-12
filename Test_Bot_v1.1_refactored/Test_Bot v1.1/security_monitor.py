"""
Advanced security monitoring and backend change detection system
Specifically designed for Pokemon Center and other major retailers
"""

import asyncio
import aiohttp
import hashlib
import json
import re
import logging
from typing import Dict, List, Optional, Set, Tuple
from datetime import datetime, timedelta
from bs4 import BeautifulSoup
import difflib

logger = logging.getLogger(__name__)

class WebsiteFingerprint:
    """Store and compare website fingerprints"""
    
    def __init__(self):
        self.fingerprints = {}
        self.changes_log = []
        
    def generate_fingerprint(self, url: str, response: aiohttp.ClientResponse, 
                           html: str) -> Dict:
        """Generate comprehensive fingerprint of website"""
        soup = BeautifulSoup(html, 'html.parser')
        
        fingerprint = {
            'url': url,
            'timestamp': datetime.now().isoformat(),
            'status_code': response.status,
            'headers': dict(response.headers),
            'cookies': [str(c) for c in response.cookies],
            
            # Security headers
            'security_headers': {
                'cf-ray': response.headers.get('CF-RAY'),
                'x-frame-options': response.headers.get('X-Frame-Options'),
                'content-security-policy': response.headers.get('Content-Security-Policy'),
                'strict-transport-security': response.headers.get('Strict-Transport-Security'),
                'x-content-type-options': response.headers.get('X-Content-Type-Options'),
                'x-xss-protection': response.headers.get('X-XSS-Protection'),
                'server': response.headers.get('Server'),
            },
            
            # HTML structure
            'html_hash': hashlib.sha256(html.encode()).hexdigest(),
            'html_size': len(html),
            
            # JavaScript analysis
            'scripts': self._analyze_scripts(soup),
            
            # Forms and inputs
            'forms': self._analyze_forms(soup),
            
            # API endpoints
            'api_endpoints': self._extract_api_endpoints(html),
            
            # Anti-bot measures
            'anti_bot': self._detect_antibot_measures(html, soup),
            
            # Performance metrics
            'load_time': response.headers.get('X-Response-Time'),
            
            # Specific to Pokemon Center
            'pokemon_center_specific': self._analyze_pokemon_center(soup, html) if 'pokemoncenter' in url else None
        }
        
        return fingerprint
    
    def _analyze_scripts(self, soup: BeautifulSoup) -> Dict:
        """Analyze JavaScript files and inline scripts"""
        scripts = {
            'external': [],
            'inline': [],
            'total_count': 0,
            'libraries_detected': []
        }
        
        for script in soup.find_all('script'):
            scripts['total_count'] += 1
            
            if script.get('src'):
                src = script['src']
                scripts['external'].append({
                    'src': src,
                    'hash': hashlib.md5(src.encode()).hexdigest(),
                    'type': script.get('type', 'text/javascript')
                })
                
                # Detect common libraries
                if 'jquery' in src.lower():
                    scripts['libraries_detected'].append('jQuery')
                elif 'react' in src.lower():
                    scripts['libraries_detected'].append('React')
                elif 'angular' in src.lower():
                    scripts['libraries_detected'].append('Angular')
                elif 'vue' in src.lower():
                    scripts['libraries_detected'].append('Vue.js')
                elif 'cloudflare' in src.lower():
                    scripts['libraries_detected'].append('Cloudflare')
                elif 'recaptcha' in src.lower():
                    scripts['libraries_detected'].append('reCAPTCHA')
                elif 'gtm' in src.lower() or 'googletagmanager' in src.lower():
                    scripts['libraries_detected'].append('Google Tag Manager')
            else:
                # Inline script
                content = script.string or ''
                scripts['inline'].append({
                    'content_hash': hashlib.md5(content.encode()).hexdigest(),
                    'length': len(content),
                    'contains_api_key': bool(re.search(r'api[_-]?key|apiKey', content, re.I))
                })
        
        return scripts
    
    def _analyze_forms(self, soup: BeautifulSoup) -> List[Dict]:
        """Analyze forms on the page"""
        forms = []
        
        for form in soup.find_all('form'):
            form_data = {
                'action': form.get('action', ''),
                'method': form.get('method', 'get').upper(),
                'id': form.get('id'),
                'class': form.get('class'),
                'inputs': [],
                'has_csrf': False,
                'has_captcha': False
            }
            
            # Analyze inputs
            for input_elem in form.find_all(['input', 'select', 'textarea']):
                input_type = input_elem.get('type', 'text')
                input_name = input_elem.get('name', '')
                
                form_data['inputs'].append({
                    'type': input_type,
                    'name': input_name,
                    'required': input_elem.get('required') is not None
                })
                
                # Check for CSRF token
                if 'csrf' in input_name.lower() or 'token' in input_name.lower():
                    form_data['has_csrf'] = True
                
                # Check for CAPTCHA
                if 'captcha' in input_name.lower() or 'recaptcha' in str(input_elem):
                    form_data['has_captcha'] = True
            
            forms.append(form_data)
        
        return forms
    
    def _extract_api_endpoints(self, html: str) -> List[str]:
        """Extract API endpoints from HTML and JavaScript"""
        endpoints = set()
        
        # Common API patterns
        api_patterns = [
            r'["\'](/api/[^"\']+)["\']',
            r'["\'](/v\d+/[^"\']+)["\']',
            r'["\'](/rest/[^"\']+)["\']',
            r'["\'](/graphql[^"\']*)["\']',
            r'fetch\(["\']([^"\']+)["\']',
            r'axios\.[get|post|put|delete]+\(["\']([^"\']+)["\']',
            r'XMLHttpRequest.*open\([^,]+,\s*["\']([^"\']+)["\']'
        ]
        
        for pattern in api_patterns:
            matches = re.findall(pattern, html, re.IGNORECASE)
            endpoints.update(matches)
        
        # Filter out non-API URLs
        filtered = []
        for endpoint in endpoints:
            if not any(ext in endpoint for ext in ['.css', '.js', '.jpg', '.png', '.gif', '.svg']):
                filtered.append(endpoint)
        
        return list(set(filtered))[:20]  # Limit to 20 endpoints
    
    def _detect_antibot_measures(self, html: str, soup: BeautifulSoup) -> Dict:
        """Detect anti-bot and security measures"""
        measures = {
            'cloudflare': False,
            'cloudflare_challenge': False,
            'recaptcha': False,
            'hcaptcha': False,
            'datadome': False,
            'perimeter_x': False,
            'akamai': False,
            'imperva': False,
            'rate_limiting': False,
            'fingerprinting': False,
            'bot_detection_scripts': []
        }
        
        html_lower = html.lower()
        
        # Cloudflare detection
        if 'cloudflare' in html_lower or 'cf-ray' in html_lower:
            measures['cloudflare'] = True
        if 'checking your browser' in html_lower or 'cf-browser-verification' in html_lower:
            measures['cloudflare_challenge'] = True
        
        # CAPTCHA detection
        if 'g-recaptcha' in html_lower or 'grecaptcha' in html_lower:
            measures['recaptcha'] = True
        if 'h-captcha' in html_lower or 'hcaptcha' in html_lower:
            measures['hcaptcha'] = True
        
        # Other protection services
        if 'datadome' in html_lower:
            measures['datadome'] = True
        if 'perimeterx' in html_lower or '_px' in html_lower:
            measures['perimeter_x'] = True
        if 'akamai' in html_lower:
            measures['akamai'] = True
        if 'imperva' in html_lower or 'incapsula' in html_lower:
            measures['imperva'] = True
        
        # Fingerprinting detection
        fingerprint_patterns = [
            'fingerprint', 'fp.js', 'device-fingerprint',
            'canvas-fingerprint', 'browser-fingerprint'
        ]
        if any(pattern in html_lower for pattern in fingerprint_patterns):
            measures['fingerprinting'] = True
        
        # Bot detection scripts
        for script in soup.find_all('script', src=True):
            src = script['src'].lower()
            if any(pattern in src for pattern in ['bot-detect', 'antibot', 'challenge']):
                measures['bot_detection_scripts'].append(script['src'])
        
        return measures
    
    def _analyze_pokemon_center(self, soup: BeautifulSoup, html: str) -> Dict:
        """Pokemon Center specific analysis"""
        analysis = {
            'product_api': None,
            'cart_api': None,
            'search_api': None,
            'availability_check': None,
            'queue_system': False,
            'member_exclusive': False,
            'add_to_cart_button': None
        }
        
        # Look for API endpoints
        api_patterns = {
            'product_api': r'/api/products?/[\w-]+',
            'cart_api': r'/api/cart|/cart/add',
            'search_api': r'/api/search|/search/products',
            'availability_api': r'/api/availability|/stock/check'
        }
        
        for key, pattern in api_patterns.items():
            match = re.search(pattern, html, re.IGNORECASE)
            if match:
                analysis[key] = match.group(0)
        
        # Check for queue system (like Queue-it)
        if 'queue' in html.lower() or 'waiting room' in html.lower():
            analysis['queue_system'] = True
        
        # Check for member exclusive
        if 'member exclusive' in html.lower() or 'members only' in html.lower():
            analysis['member_exclusive'] = True
        
        # Find add to cart button
        add_to_cart = soup.find('button', {'id': re.compile('add-to-cart|addToCart', re.I)})
        if add_to_cart:
            analysis['add_to_cart_button'] = {
                'id': add_to_cart.get('id'),
                'class': add_to_cart.get('class'),
                'disabled': add_to_cart.get('disabled') is not None,
                'text': add_to_cart.text.strip()
            }
        
        return analysis
    
    def compare_fingerprints(self, old_fp: Dict, new_fp: Dict) -> Dict:
        """Compare two fingerprints and identify changes"""
        changes = {
            'timestamp': datetime.now().isoformat(),
            'url': new_fp['url'],
            'severity': 'LOW',
            'changes': []
        }
        
        # Check security headers
        old_sec = old_fp.get('security_headers', {})
        new_sec = new_fp.get('security_headers', {})
        
        for header, value in new_sec.items():
            if old_sec.get(header) != value:
                changes['changes'].append({
                    'type': 'security_header',
                    'header': header,
                    'old': old_sec.get(header),
                    'new': value
                })
                if header in ['cf-ray', 'content-security-policy']:
                    changes['severity'] = 'MEDIUM'
        
        # Check anti-bot measures
        old_anti = old_fp.get('anti_bot', {})
        new_anti = new_fp.get('anti_bot', {})
        
        for measure, status in new_anti.items():
            if old_anti.get(measure) != status and status:
                changes['changes'].append({
                    'type': 'anti_bot',
                    'measure': measure,
                    'enabled': status
                })
                if measure in ['cloudflare_challenge', 'recaptcha', 'hcaptcha']:
                    changes['severity'] = 'HIGH'
        
        # Check JavaScript changes
        old_scripts = old_fp.get('scripts', {})
        new_scripts = new_fp.get('scripts', {})
        
        if old_scripts.get('total_count') != new_scripts.get('total_count'):
            changes['changes'].append({
                'type': 'javascript',
                'change': 'script_count',
                'old': old_scripts.get('total_count'),
                'new': new_scripts.get('total_count')
            })
        
        # Check API endpoints
        old_apis = set(old_fp.get('api_endpoints', []))
        new_apis = set(new_fp.get('api_endpoints', []))
        
        added_apis = new_apis - old_apis
        removed_apis = old_apis - new_apis
        
        if added_apis or removed_apis:
            changes['changes'].append({
                'type': 'api_endpoints',
                'added': list(added_apis),
                'removed': list(removed_apis)
            })
            if removed_apis:
                changes['severity'] = 'HIGH'
        
        # Pokemon Center specific
        if new_fp.get('pokemon_center_specific'):
            old_pc = old_fp.get('pokemon_center_specific', {})
            new_pc = new_fp['pokemon_center_specific']
            
            if old_pc.get('queue_system') != new_pc.get('queue_system'):
                changes['changes'].append({
                    'type': 'pokemon_center',
                    'change': 'queue_system',
                    'enabled': new_pc.get('queue_system')
                })
                if new_pc.get('queue_system'):
                    changes['severity'] = 'CRITICAL'
        
        return changes if changes['changes'] else None

class SecurityMonitorAdvanced:
    """Advanced security monitoring system"""
    
    def __init__(self):
        self.fingerprint_manager = WebsiteFingerprint()
        self.monitoring_sites = {
            'pokemoncenter.com': {
                'url': 'https://www.pokemoncenter.com',
                'interval': 300,  # 5 minutes
                'last_check': None,
                'alerts_enabled': True
            },
            'walmart.com': {
                'url': 'https://www.walmart.com/browse/toys/pokemon-trading-cards/4171_4191194_2478336',
                'interval': 600,  # 10 minutes
                'last_check': None,
                'alerts_enabled': True
            },
            'target.com': {
                'url': 'https://www.target.com/s?searchTerm=pokemon+cards',
                'interval': 600,
                'last_check': None,
                'alerts_enabled': True
            }
        }
        self.session = None
        self.alerts_queue = asyncio.Queue()
        
    async def monitor_site(self, site_key: str) -> Optional[Dict]:
        """Monitor a specific site for changes"""
        site_config = self.monitoring_sites.get(site_key)
        if not site_config:
            return None
        
        # Check if it's time to monitor
        now = datetime.now()
        if site_config['last_check']:
            time_diff = (now - site_config['last_check']).total_seconds()
            if time_diff < site_config['interval']:
                return None
        
        if not self.session:
            self.session = aiohttp.ClientSession()
        
        try:
            # Fetch the site
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
                'Accept-Language': 'en-US,en;q=0.5',
                'Accept-Encoding': 'gzip, deflate, br',
                'DNT': '1',
                'Connection': 'keep-alive',
                'Upgrade-Insecure-Requests': '1'
            }
            
            async with self.session.get(
                site_config['url'],
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=30)
            ) as response:
                
                html = await response.text()
                
                # Generate fingerprint
                new_fingerprint = self.fingerprint_manager.generate_fingerprint(
                    site_config['url'],
                    response,
                    html
                )
                
                # Compare with previous fingerprint
                old_fingerprint = self.fingerprint_manager.fingerprints.get(site_key)
                
                changes = None
                if old_fingerprint:
                    changes = self.fingerprint_manager.compare_fingerprints(
                        old_fingerprint,
                        new_fingerprint
                    )
                
                # Store new fingerprint
                self.fingerprint_manager.fingerprints[site_key] = new_fingerprint
                site_config['last_check'] = now
                
                # Generate alert if changes detected
                if changes and site_config['alerts_enabled']:
                    alert = self.generate_alert(site_key, changes, new_fingerprint)
                    await self.alerts_queue.put(alert)
                    return alert
                
        except asyncio.TimeoutError:
            logger.error(f"Timeout monitoring {site_key}")
        except Exception as e:
            logger.error(f"Error monitoring {site_key}: {e}")
        
        return None
    
    def generate_alert(self, site_key: str, changes: Dict, 
                      fingerprint: Dict) -> Dict:
        """Generate security alert"""
        alert = {
            'site': site_key,
            'timestamp': datetime.now(),
            'severity': changes['severity'],
            'changes': changes['changes'],
            'fingerprint_summary': {
                'anti_bot': fingerprint.get('anti_bot', {}),
                'security_headers': fingerprint.get('security_headers', {}),
                'script_count': fingerprint.get('scripts', {}).get('total_count', 0)
            },
            'recommendations': self.get_recommendations(changes)
        }
        
        return alert
    
    def get_recommendations(self, changes: Dict) -> List[str]:
        """Get recommendations based on detected changes"""
        recommendations = []
        
        for change in changes['changes']:
            if change['type'] == 'anti_bot':
                if change['measure'] == 'cloudflare_challenge':
                    recommendations.append(
                        "Enable cloudscraper or use undetected-chromedriver"
                    )
                elif change['measure'] in ['recaptcha', 'hcaptcha']:
                    recommendations.append(
                        "Manual intervention required - CAPTCHA detected"
                    )
                elif change['measure'] == 'rate_limiting':
                    recommendations.append(
                        "Increase delays between requests"
                    )
            
            elif change['type'] == 'api_endpoints':
                if change.get('removed'):
                    recommendations.append(
                        "API endpoints changed - update scraping logic"
                    )
            
            elif change['type'] == 'pokemon_center':
                if change.get('change') == 'queue_system':
                    recommendations.append(
                        "Queue system active - automated purchasing will fail"
                    )
        
        return recommendations
    
    async def run_continuous_monitoring(self):
        """Run continuous monitoring for all sites"""
        while True:
            try:
                tasks = []
                for site_key in self.monitoring_sites:
                    task = asyncio.create_task(self.monitor_site(site_key))
                    tasks.append(task)
                
                results = await asyncio.gather(*tasks, return_exceptions=True)
                
                # Process results
                for result in results:
                    if isinstance(result, dict) and result:
                        logger.warning(f"Security change detected: {result}")
                
                # Wait before next cycle
                await asyncio.sleep(60)  # Check every minute
                
            except Exception as e:
                logger.error(f"Error in continuous monitoring: {e}")
                await asyncio.sleep(60)
    
    async def get_pending_alerts(self) -> List[Dict]:
        """Get all pending security alerts"""
        alerts = []
        while not self.alerts_queue.empty():
            try:
                alert = await self.alerts_queue.get()
                alerts.append(alert)
            except:
                break
        return alerts