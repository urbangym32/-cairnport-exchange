// Review of f6b3f44: tamper with a VEY multisig tx set (the proposer's view) to check that wallet2's sign_multisig signs only
// the transaction described by the set's construction data, which is what describe_transfer shows.
// Built against the pinned VEY wallet source (vendor/veylorah-core + patches/haveno-monero), see build.sh.
//
//   multisig_tamper <wallet file> <password file> inspect <txset hex file>
//   multisig_tamper <wallet file> <password file> <mode> <txset hex file> <out hex file> [address]
// modes changing the transaction itself (construction data untouched): tx-vout tx-fee tx-unlock tx-extra
// modes changing the construction data (what describe_transfer reads):  cd-dest cd-amount cd-unlock cd-extra cd-change
#include <fstream>
#include <iostream>
#include <sstream>
#include "wallet/wallet2.h"
#include "cryptonote_basic/cryptonote_format_utils.h"
#include "string_tools.h"
#include "serialization/binary_archive.h"

using namespace cryptonote;

static std::string read_file(const std::string &p) { std::ifstream f(p); std::stringstream s; s << f.rdbuf(); std::string r = s.str(); while (!r.empty() && (r.back() == '\n' || r.back() == ' ')) r.pop_back(); return r; }

static std::string key_of(const tx_out &o) {
  if (const auto *t = boost::get<txout_to_tagged_key>(&o.target)) return epee::string_tools::pod_to_hex(t->key);
  if (const auto *k = boost::get<txout_to_key>(&o.target)) return epee::string_tools::pod_to_hex(k->key);
  return "?";
}

static void flip(tx_out &o) {
  if (auto *t = boost::get<txout_to_tagged_key>(&o.target)) t->key.data[0] ^= 1;
  else if (auto *k = boost::get<txout_to_key>(&o.target)) k->key.data[0] ^= 1;
}

static void inspect(const tools::wallet2::multisig_tx_set &s) {
  std::cout << "{\"txs\":[";
  for (size_t n = 0; n < s.m_ptx.size(); ++n) {
    const auto &p = s.m_ptx[n];
    const auto &cd = p.construction_data;
    std::cout << (n ? "," : "") << "{\"hash\":\"" << epee::string_tools::pod_to_hex(get_transaction_hash(p.tx)) << "\",\"unlock_time\":" << p.tx.unlock_time
              << ",\"rct_fee\":" << p.tx.rct_signatures.txnFee << ",\"extra\":\"" << epee::string_tools::buff_to_hex_nodelimer(std::string(p.tx.extra.begin(), p.tx.extra.end()))
              << "\",\"vout\":[";
    for (size_t i = 0; i < p.tx.vout.size(); ++i) std::cout << (i ? "," : "") << "\"" << key_of(p.tx.vout[i]) << "\"";
    std::cout << "],\"cd_extra\":\"" << epee::string_tools::buff_to_hex_nodelimer(std::string(cd.extra.begin(), cd.extra.end())) << "\",\"cd_unlock_time\":" << cd.unlock_time << ",\"cd_change\":" << cd.change_dts.amount << ",\"cd_dsts\":[";
    for (size_t i = 0; i < cd.splitted_dsts.size(); ++i)
      std::cout << (i ? "," : "") << "{\"address\":\"" << get_account_address_as_str(TESTNET, cd.splitted_dsts[i].is_subaddress, cd.splitted_dsts[i].addr) << "\",\"amount\":" << cd.splitted_dsts[i].amount << "}";
    std::cout << "],\"signers\":" << s.m_signers.size() << "}";
  }
  std::cout << "]}" << std::endl;
}

// Serializes the set exactly as tampered. wallet2::save_multisig_tx is not used: it rewrites construction_data.extra
// from the transaction's extra (get_construction_data_with_decrypted_short_payment_id), which would undo a cd-extra tamper.
static std::string raw_save(const tools::wallet2 &w, const tools::wallet2::multisig_tx_set &s) {
  std::ostringstream oss;
  binary_archive<true> ar(oss);
  tools::wallet2::multisig_tx_set c = s;
  if (!::serialization::serialize(ar, c)) throw std::runtime_error("serialize failed");
  return std::string("Monero multisig unsigned tx set\001") + w.encrypt_with_view_secret_key(oss.str());
}

int main(int argc, char **argv) {
  if (argc < 5) { std::cerr << "usage: see source" << std::endl; return 2; }
  const std::string wallet = argv[1], mode = argv[3];
  tools::wallet2 w(TESTNET, 1, true);
  w.load(wallet, epee::wipeable_string(read_file(argv[2])));
  std::string blob;
  if (!epee::string_tools::parse_hexstr_to_binbuff(read_file(argv[4]), blob)) { std::cerr << "bad hex" << std::endl; return 2; }
  tools::wallet2::multisig_tx_set s;
  if (!w.parse_multisig_tx_from_str(blob, s)) { std::cerr << "cannot parse multisig tx set" << std::endl; return 2; }
  if (mode == "inspect") { inspect(s); return 0; }
  if (argc < 6) return 2;
  auto &p = s.m_ptx.at(0);
  auto &cd = p.construction_data;
  address_parse_info other{};
  if (argc > 6 && !get_account_address_from_str(other, TESTNET, argv[6])) { std::cerr << "bad address" << std::endl; return 2; }
  const uint64_t delta = 100000000000ull; // 0.1 VEY
  if (mode == "tx-vout") flip(p.tx.vout.at(0));
  else if (mode == "tx-fee") p.tx.rct_signatures.txnFee += delta;
  else if (mode == "tx-unlock") p.tx.unlock_time = 999999;
  else if (mode == "tx-extra") { const uint8_t pid[] = {2, 9, 1, 1, 2, 3, 4, 5, 6, 7, 8}; p.tx.extra.insert(p.tx.extra.end(), pid, pid + sizeof(pid)); }
  else if (mode == "cd-dest") { for (auto &d : cd.splitted_dsts) if (d.amount != cd.change_dts.amount || !(d.addr == cd.change_dts.addr)) { d.addr = other.address; d.is_subaddress = other.is_subaddress; break; } }
  else if (mode == "cd-amount") { for (auto &d : cd.splitted_dsts) if (!(d.addr == cd.change_dts.addr)) { d.amount -= delta; break; } }
  else if (mode == "cd-unlock") cd.unlock_time = 999999;
  else if (mode == "cd-extra") { const uint8_t pid[] = {2, 9, 1, 1, 2, 3, 4, 5, 6, 7, 8}; cd.extra.insert(cd.extra.end(), pid, pid + sizeof(pid)); }
  else if (mode == "cd-change") {
    for (auto &d : cd.splitted_dsts) if (!(d.addr == cd.change_dts.addr)) { d.amount -= delta; break; }
    tx_destination_entry e(delta, other.address, other.is_subaddress);
    cd.splitted_dsts.push_back(e);
  }
  else if (mode == "cd-sources") {  // 0035 (CR F8): an input that is not an escrow output (its real ring member replaced)
    auto &src = cd.sources.at(0);
    src.outputs.at(src.real_output).second.dest = rct::pkGen();
  }
  else { std::cerr << "unknown mode " << mode << std::endl; return 2; }
  std::ofstream(argv[5]) << epee::string_tools::buff_to_hex_nodelimer(raw_save(w, s));
  std::cout << "{\"tampered\":\"" << mode << "\"}" << std::endl;
  return 0;
}
