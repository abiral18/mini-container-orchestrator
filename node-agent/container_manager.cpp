#include <iostream>
#include <string>
#include <cstdlib>
#include <cstdio>
#include <array>
#include <sstream>

// Execute a shell command and capture output
std::string exec_cmd(const std::string& cmd) {
    std::array<char, 256> buffer;
    std::string result;
    FILE* pipe = popen(cmd.c_str(), "r");
    if (!pipe) return "ERROR";
    while (fgets(buffer.data(), buffer.size(), pipe) != nullptr) {
        result += buffer.data();
    }
    pclose(pipe);
    // Trim trailing newline
    while (!result.empty() && (result.back() == '\n' || result.back() == '\r')) {
        result.pop_back();
    }
    return result;
}

int main(int argc, char* argv[]) {
    if (argc < 2) {
        std::cerr << "Usage: container_manager <command> [args...]" << std::endl;
        std::cerr << "Commands: launch <image> <pod_id>, stop <container_id>, health <container_id>, list" << std::endl;
        return 1;
    }

    std::string command = argv[1];

    if (command == "launch" && argc >= 4) {
        std::string image = argv[2];
        std::string pod_id = argv[3];
        // Launch a container with the pod_id as the name
        std::string cmd = "docker run -d --name " + pod_id + " " + image + " 2>&1";
        std::string container_id = exec_cmd(cmd);

        if (container_id.find("Error") != std::string::npos ||
            container_id.find("error") != std::string::npos) {
            std::cout << "{\"status\": \"error\", \"message\": \"" << container_id << "\"}" << std::endl;
            return 1;
        }
        // Get short container ID
        std::string short_id = container_id.substr(0, 12);
        std::cout << "{\"status\": \"running\", \"container_id\": \"" << short_id << "\", \"pod_id\": \"" << pod_id << "\"}" << std::endl;

    } else if (command == "stop" && argc >= 3) {
        std::string target = argv[2];  // container_id or pod_id/name
        std::string stop_out = exec_cmd("docker stop " + target + " 2>&1");
        std::string rm_out = exec_cmd("docker rm " + target + " 2>&1");
        std::cout << "{\"status\": \"stopped\", \"target\": \"" << target << "\"}" << std::endl;

    } else if (command == "health" && argc >= 3) {
        std::string target = argv[2];
        std::string state = exec_cmd("docker inspect -f '{{.State.Status}}' " + target + " 2>&1");

        if (state == "running") {
            std::cout << "{\"status\": \"healthy\", \"target\": \"" << target << "\", \"state\": \"running\"}" << std::endl;
        } else {
            std::cout << "{\"status\": \"unhealthy\", \"target\": \"" << target << "\", \"state\": \"" << state << "\"}" << std::endl;
        }

    } else if (command == "list") {
        std::string output = exec_cmd("docker ps --format '{{.Names}} {{.Status}}' 2>&1");
        std::cout << output << std::endl;

    } else {
        std::cerr << "Unknown command or missing args: " << command << std::endl;
        return 1;
    }

    return 0;
}
