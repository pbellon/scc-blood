#pragma once
#include <vector>
namespace demo {
class Widget {
public:
    std::vector<int> values;
    int count() const;
};
}
